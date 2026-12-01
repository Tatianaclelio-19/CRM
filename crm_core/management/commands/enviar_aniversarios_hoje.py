from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db.models import Q
from django.core.signing import TimestampSigner
from django.core.mail import EmailMultiAlternatives, get_connection
from django.conf import settings
from crm_core.models import Cliente, Interacao
from django.urls import reverse


class Command(BaseCommand):
    help = "Envia automaticamente e-mails de feliz aniversário aos clientes elegíveis (Opt-in RGPD) que fazem anos hoje."

    def add_arguments(self, parser):
        parser.add_argument(
            '--dominio',
            type=str,
            default='http://127.0.0.1:8000',
            help='URL base do CRM para gerar o link de opt-out RGPD (ex: https://crm.dominio.pt)'
        )

    def handle(self, *args, **options):
        hoje = timezone.now().date()
        dominio_base = options['dominio'].rstrip('/')

        # 1. Filtrar clientes ativos, com Opt-in RGPD, e-mail válido e aniversário HOJE
        aniversariantes = Cliente.objects.filter(
            is_ativo=True,
            consentimento_marketing=True,
            data_nascimento__month=hoje.month,
            data_nascimento__day=hoje.day
        ).exclude(
            Q(email_principal__isnull=True) | Q(email_principal='')
        )

        if not aniversariantes.exists():
            self.stdout.write(self.style.WARNING(f"🎂 [{hoje.strftime('%d/%m/%Y')}] Nenhum aniversariante elegível hoje."))
            return

        signer = TimestampSigner()
        email_remetente = getattr(settings, 'DEFAULT_FROM_EMAIL', 'consultora@crmimobiliario.pt')
        enviados = 0
        ignorados_duplicados = 0

        connection = get_connection()
        connection.open()

        try:
            for cliente in aniversariantes:
                # 2. Proteção Anti-Duplicação: verifica se já enviou parabéns este ano
                ja_enviado_este_ano = Interacao.objects.filter(
                    cliente=cliente,
                    tipo='email',
                    resumo__icontains='Feliz Aniversário Automático',
                    data_interacao__year=hoje.year
                ).exists()

                if ja_enviado_este_ano:
                    ignorados_duplicados += 1
                    continue

                nome_completo_limpo = " ".join(str(cliente.nome_completo).splitlines()).strip()
                primeiro_nome = nome_completo_limpo.split()[0] if nome_completo_limpo else "Cliente"
                email_limpo = "".join(str(cliente.email_principal).splitlines()).strip()

                if '@' not in email_limpo:
                    continue

                # 3. Gerar link único e assinado para Cancelar Consentimento (RGPD)
                token = signer.sign(str(cliente.pk))
                caminho_optout = reverse('cancelar_consentimento_rgpd', args=[token])
                link_optout = f"{dominio_base}{caminho_optout}"

                assunto = f"🎂 Muitos Parabéns, {primeiro_nome}! Um dia muito feliz"

                corpo_html = f"""
                <div style="background-color: #f1f5f9; padding: 30px 15px; font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;">
                    <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" align="center" style="max-width: 600px; width: 100%; background-color: #ffffff; border-radius: 6px; overflow: hidden; border: 1px solid #d1d5db;">
                        <tr>
                            <td align="center" style="background-color: #1B3258; padding: 36px 30px 32px 30px;">
                                <p style="margin: 0 0 12px 0; font-size: 11px; letter-spacing: 3px; text-transform: uppercase; color: #cbd5e1; font-weight: 600;">
                                    ——— &nbsp; UM DIA ESPECIAL &nbsp; ———
                                </p>
                                <h1 style="margin: 0; font-family: Georgia, 'Times New Roman', serif; font-size: 32px; font-weight: normal; color: #ffffff;">
                                    Feliz Aniversário!
                                </h1>
                            </td>
                        </tr>
                        <tr>
                            <td style="background-color: #cbd5e1; height: 3px; font-size: 0; line-height: 0;">&nbsp;</td>
                        </tr>
                        <tr>
                            <td style="padding: 40px 42px 32px 42px; color: #1e293b; text-align: center;">
                                <p style="margin: 0 0 22px 0; font-family: Georgia, 'Times New Roman', serif; font-size: 20px; color: #1B3258;">
                                    Olá, <strong>{primeiro_nome}</strong>,
                                </p>
                                <p style="margin: 0 0 20px 0; font-size: 16px; line-height: 1.75; color: #334155;">
                                    Hoje o dia pede uma pausa para celebrar! Desejo-lhe um aniversário repleto de alegria, saúde e momentos felizes ao lado de quem mais gosta.
                                </p>
                                <p style="margin: 0 0 28px 0; font-size: 16px; line-height: 1.75; color: #334155;">
                                    Que este novo ciclo lhe traga conquistas luminosas e novos motivos para sorrir — dentro e fora de casa.
                                </p>
                                <table role="presentation" width="140" cellspacing="0" cellpadding="0" border="0" align="center" style="margin: 0 auto 26px auto;">
                                    <tr>
                                        <td style="border-top: 1.5px solid #1B3258; font-size: 0; line-height: 0;">&nbsp;</td>
                                    </tr>
                                </table>
                                <p style="margin: 0 0 4px 0; font-size: 15px; color: #475569;">
                                    Com os melhores cumprimentos e um grande abraço,
                                </p>
                                <p style="margin: 12px 0 2px 0; font-family: Georgia, 'Times New Roman', serif; font-size: 18px; font-weight: bold; color: #1B3258;">
                                    A sua Consultora Imobiliária
                                </p>
                                <p style="margin: 0; font-size: 11px; letter-spacing: 2.5px; text-transform: uppercase; color: #64748b; font-weight: 600;">
                                    RE/MAX TEAM GROUP
                                </p>
                            </td>
                        </tr>
                    </table>
                    <div style="max-width: 600px; margin: 16px auto 0 auto; font-size: 12px; color: #64748b; text-align: center;">
                        <p style="margin: 0 0 4px 0;">Recebeu esta comunicação porque autorizou o envio de informações comerciais (RGPD).</p>
                        <p style="margin: 0;">Se desejar deixar de receber estas comunicações, <a href="{link_optout}" style="color: #be123c; font-weight: bold;">clique aqui para cancelar o seu consentimento</a>.</p>
                    </div>
                </div>
                """

                corpo_texto = (
                    f"Olá, {primeiro_nome}!\n\n"
                    f"Hoje o dia pede uma pausa para celebrar! Desejo-lhe um aniversário repleto de alegria, saúde e momentos felizes.\n\n"
                    f"Com os melhores cumprimentos,\nA sua Consultora Imobiliária - RE/MAX TEAM GROUP\n\n"
                    f"---\nPara cancelar o seu consentimento RGPD, aceda a: {link_optout}"
                )

                email = EmailMultiAlternatives(
                    subject=assunto,
                    body=corpo_texto,
                    from_email=email_remetente,
                    to=[email_limpo],
                    connection=connection
                )
                email.attach_alternative(corpo_html, "text/html")
                email.send()

                # 4. Registar automaticamente no Histórico do Cliente
                Interacao.objects.create(
                    cliente=cliente,
                    tipo='email',
                    resumo=f"🎂 Feliz Aniversário Automático ({hoje.year}): {assunto}",
                    detalhes="E-mail de aniversário enviado automaticamente com template RE/MAX Team Group e link de opt-out RGPD."
                )
                enviados += 1
                self.stdout.write(self.style.SUCCESS(f"✉️ Parabéns enviados para {nome_completo_limpo} ({email_limpo})"))

        finally:
            connection.close()

        self.stdout.write(self.style.SUCCESS(
            f"✅ Concluído: {enviados} enviado(s), {ignorados_duplicados} já tinham recebido hoje."
        ))