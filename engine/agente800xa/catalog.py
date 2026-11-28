"""Catálogo de conhecimento do agente: temas, causas-raiz e textos em linguagem simples.

Cada KPI do MCS Analyzer é ligado a um GRUPO (causa comum). O grupo tem:
  tema, página da interface, criticidade (1-3), esforço da correção, se é oportunidade
  de manutenção e os textos (problema, impacto, ação) usados pelos insights.
KPIs desconhecidos caem num grupo genérico do seu tema, então novos KPIs não quebram o agente.
"""
from __future__ import annotations

import re

THEMES = ["Infraestrutura", "Sistema operacional", "Rede e domínio", "800xA", "Controladores",
          "Virtualização", "Segurança", "Atualizações"]

PAGES = {
    "visao_geral": "Visão geral – prioridades",
    "saude": "Saúde do sistema",
    "riscos": "Vulnerabilidades e riscos operacionais",
    "atualizacoes": "Atualizações tecnológicas",
    "manutencao": "Oportunidades de manutenção",
}

# grupo -> metadados. kpis: lista exata de nomes; pattern: regex aplicada se não houver match exato
GROUPS: dict[str, dict] = {
    # ---------------- saúde ----------------
    "recursos": dict(theme="Infraestrutura", page="saude", crit=2, effort="médio", maint=True,
        title="Recursos de hardware no limite",
        problem="estão com CPU, memória ou processos acima do recomendado",
        impact="Telas lentas e travamentos em operação.",
        action="Identificar os processos que mais consomem e avaliar ampliação de memória ou redistribuição de carga.",
        kpis=["CPU Load, xA", "Physical RAM Utilization, xA", "Virtual RAM Utilization, xA", "Processes Virtual RAM, xA"]),
    "disco": dict(theme="Infraestrutura", page="saude", crit=3, effort="baixo", maint=True,
        title="Disco quase cheio",
        problem="estão com o disco do sistema ou de dados acima do limite da ABB",
        impact="Com disco cheio o 800xA para de gravar histórico, logs e backups e pode travar.",
        action="Limpar arquivos temporários, logs e backups antigos; mover dados para outro volume ou ampliar o disco.",
        kpis=["System Disk Utilization, xA", "800xA Temp Disk Utilization, xA", "Non-System Disks Utilization, xA"]),
    "disco_saude": dict(theme="Infraestrutura", page="saude", crit=2, effort="baixo", maint=True,
        title="Saúde dos discos sem verificação",
        problem="não informaram fragmentação, integridade ou setores defeituosos do disco",
        impact="Sem esse dado, uma falha de disco pode não ser percebida a tempo.",
        action="Habilitar a coleta (serviço de desfragmentação/SMART) e rodar o chkdsk agendado.",
        kpis=["Disk Fragmentation, xA FL", "Disk File System Integrity, xA", "Disk Bad Sectors, xA"]),
    "video": dict(theme="Infraestrutura", page="saude", crit=1, effort="baixo", maint=False,
        title="Placa de vídeo sem dados de memória",
        problem="não informaram a memória da placa de vídeo (requisito mínimo das estações de operação)",
        impact="Estações abaixo do requisito gráfico podem ficar lentas nas telas de processo.",
        action="Conferir o driver de vídeo e o requisito mínimo do 800xA para estações de operação.",
        kpis=["Graphic Card RAM Size, xA"]),
    "eventos_log": dict(theme="Sistema operacional", page="saude", crit=3, effort="médio", maint=True,
        title="Erros críticos no log do Windows",
        problem="registraram eventos críticos ou de erro do Windows (desligamentos inesperados, falhas de driver ou de serviço)",
        impact="São sinais precoces de falha de hardware, driver ou energia, o tipo de problema que um modelo preditivo deve antecipar.",
        action="Revisar os eventos listados nos detalhes, começando pelos 'Critical' (ex.: ID 41, desligamento inesperado) e pelos de maior contagem.",
        kpis=["Important Windows Log Events, xA"]),
    "servicos": dict(theme="Sistema operacional", page="saude", crit=3, effort="baixo", maint=True,
        title="Serviços obrigatórios parados",
        problem="têm serviços obrigatórios do 800xA ou do Windows parados ou com início incorreto",
        impact="Funções do sistema (comunicação, histórico, alarmes) podem não estar rodando.",
        action="Iniciar os serviços indicados e corrigir o tipo de inicialização para 'Automático'.",
        kpis=["Mandatory Windows Services, xA", "Windows Connection Manager Service"]),
    "autostart": dict(theme="Sistema operacional", page="manutencao", crit=1, effort="baixo", maint=True,
        title="Programas desnecessários iniciando com o Windows",
        problem="iniciam programas fora da lista recomendada junto com o Windows",
        impact="Consumo extra de recursos e maior superfície de ataque.",
        action="Remover da inicialização os programas não homologados.",
        kpis=["Auto-Start Processes, xA"]),
    "config_windows": dict(theme="Sistema operacional", page="saude", crit=1, effort="baixo", maint=True,
        title="Configurações do Windows fora do padrão",
        problem="têm configurações regionais, de energia ou de relatório de erros fora do padrão ABB",
        impact="Podem causar comportamentos inesperados (ex.: suspensão, formato de data).",
        action="Aplicar o perfil padrão de configuração do 800xA.",
        kpis=["Time Zone, xA", "Daylight Saving, xA", "System Language, xA", "System Locale, xA", "User Format, xA",
              "Power Savings, xA", "Error Reporting, xA", "Error Reporting File Size, xA"]),
    "crash": dict(theme="800xA", page="saude", crit=2, effort="médio", maint=True,
        title="Arquivos de falha do 800xA",
        problem="geraram arquivos de crash ou exceção do 800xA",
        impact="Indicam que algum componente do 800xA caiu recentemente.",
        action="Enviar os arquivos de crash ao suporte ABB e verificar o componente afetado.",
        kpis=["New Crash Files, xA", "Crash File Size, xA", "New Exception Files, xA", "Exception File Size, xA"]),
    "aplicacao_800xa": dict(theme="800xA", page="saude", crit=2, effort="médio", maint=True,
        title="Banco de dados e serviços do 800xA",
        problem="têm alertas no banco de aspectos, cache FSD ou provedores de serviço do 800xA",
        impact="Podem degradar o desempenho do servidor de aspectos e dos clientes.",
        action="Verificar replicação/fragmentação do Aspect Server e o estado dos provedores de serviço.",
        kpis=["Aspect Server - Database Structure, xA", "Aspect Server - Replication, xA", "Aspect Server - Number of objects, xA",
              "Aspect Server - Database Fragmentation, xA", "Objects in 'Lost and Found', xA", "Service Providers, xA",
              "FSD Cache Size, xA", "FSD Cache Utilization, xA", "Basic History Name, xA"]),
    "dns": dict(theme="Rede e domínio", page="saude", crit=2, effort="baixo", maint=True,
        title="Falhas de DNS",
        problem="têm falha de resolução de nomes ou registro DNS incorreto",
        impact="Clientes podem perder conexão com servidores do 800xA quando o nome não resolve.",
        action="Corrigir os servidores DNS preferencial/alternativo e o registro automático nas placas indicadas.",
        kpis=["DNS Name Resolution, xA", "Preferred DNS Server Functionality, xA", "Alternate DNS Server Functionality, xA",
              "DNS Server Automatic Registration, xA", "DNS Server IP Addresses, xA"]),
    "rede_config": dict(theme="Rede e domínio", page="saude", crit=1, effort="baixo", maint=True,
        title="Placas de rede fora do padrão",
        problem="têm placas de rede configuradas fora do padrão (NetBIOS, ordem de rotas, RSS, DHCP, máscara)",
        impact="Pode causar lentidão ou perda de comunicação entre nós.",
        action="Aplicar a configuração de rede recomendada pela ABB nas placas indicadas.",
        kpis=["NetBIOS for Control Network, xA", "NetBIOS for Client/Server Network, xA", "Routing Order, xA",
              "RNRP Network uses DHCP, xA", "RNRP IP Address Subnet Mask, xA", "Receive Side Scaling, xA",
              "Network Adapter Emulation, VMw"]),
    "rede_energia": dict(theme="Rede e domínio", page="manutencao", crit=1, effort="baixo", maint=True,
        title="Economia de energia ativa nas placas de rede",
        problem="estão com economia de energia ligada nas placas de rede",
        impact="A placa pode desligar e causar queda momentânea de comunicação.",
        action="Desativar 'Permitir que o computador desligue este dispositivo' nas placas indicadas.",
        kpis=["Power Savings (Network Cards), xA"]),
    "rnrp": dict(theme="Rede e domínio", page="saude", crit=3, effort="médio", maint=True,
        title="Quedas na rede redundante (RNRP)",
        problem="registraram quedas de caminho na rede redundante RNRP",
        impact="A rede está operando sem redundância em alguns momentos: uma segunda falha derruba a comunicação.",
        action="Verificar cabos, switches e portas do caminho indicado no log RNRP.",
        kpis=["RNRP Event Logs, xA"]),
    "pacotes": dict(theme="Rede e domínio", page="saude", crit=2, effort="médio", maint=True,
        title="Pacotes de rede com erro ou descartados",
        problem="têm pacotes de rede com erro, descartados ou cabo desconectado",
        impact="Sinal de cabo, conector ou switch com defeito.",
        action="Verificar cabo e porta do switch das placas indicadas.",
        kpis=["Erroneous Incoming Packets, xA", "Erroneous Outgoing Packets, xA", "Discarded Incoming Packets, xA",
              "Discarded Outgoing Packets, xA", "Unplugged Cable, xA"]),
    "ctrl_carga": dict(theme="Controladores", page="saude", crit=3, effort="alto", maint=True,
        title="Carga elevada nos controladores",
        problem="estão com carga de CPU, carga cíclica, memória ou comunicação acima do recomendado",
        impact="Controlador sobrecarregado pode atrasar a lógica de controle.",
        action="Rever tempos de ciclo das tarefas e distribuir aplicações entre controladores.",
        kpis=["Total System Load, AC8M", "Cyclic Load, AC8M", "Memory Consumption, AC8M", "Number of MMS Connections, AC8M",
              "MMS Communication Load, AC8M", "IAC Variables Update Rate, AC8M", "Redundant Processor-Unit Matching, AC8M"]),
    "virtualizacao": dict(theme="Virtualização", page="saude", crit=2, effort="médio", maint=True,
        title="Recursos das máquinas virtuais",
        problem="têm alertas de CPU, memória, reservas ou limites na camada de virtualização",
        impact="VMs sem reserva ou com memória trocada perdem desempenho em picos.",
        action="Ajustar reservas e limites de CPU/memória das VMs conforme o guia de virtualização do 800xA.",
        pattern=r", (VMw|ESXi)$"),
    # ---------------- riscos ----------------
    "tempo": dict(theme="Rede e domínio", page="riscos", crit=3, effort="baixo", maint=True,
        title="Sincronização de horário com falha",
        problem="têm sincronização de horário ausente, duplicada ou com desvio",
        impact="Alarmes e eventos ficam com horário errado, o que prejudica análise de ocorrências e a sequência de eventos.",
        action="Deixar uma única fonte de tempo (serviço de tempo do 800xA ou SNTP) e corrigir os desvios.",
        kpis=["Time synchronization Quality, xA", "Double Time Synchronization, xA", "Missing Time Synchronization, xA",
              "Clock Synchronization, AC8M"]),
    "dominio": dict(theme="Rede e domínio", page="riscos", crit=3, effort="médio", maint=False,
        title="Controlador de domínio com alertas",
        problem="têm alertas no controlador de domínio (autodiagnóstico, catálogo global, FSMO ou SYSVOL)",
        impact="Falha no domínio impede logon e autenticação em todo o sistema.",
        action="Rodar dcdiag e corrigir os testes que falharam; garantir catálogo global nos dois DCs.",
        kpis=["DC Self Diagnostics, xA", "Global Catalog Settings, xA", "FSMO Roles Configuration, xA",
              "FSMO Roles Operation, xA", "SysVol Replication"]),
    "sid": dict(theme="Segurança", page="riscos", crit=2, effort="alto", maint=False,
        title="Computadores clonados (SID duplicado)",
        problem="compartilham o mesmo SID do Windows com outra máquina",
        impact="Máquinas clonadas sem sysprep têm problemas de autenticação e de segurança no domínio.",
        action="Reinstalar ou aplicar sysprep nas máquinas clonadas.",
        kpis=["Windows SID, xA"]),
    "licenca": dict(theme="800xA", page="riscos", crit=3, effort="médio", maint=False,
        title="Licenças do 800xA insuficientes",
        problem="registraram violações ou limites de licença do 800xA",
        impact="Funções licenciadas (ex.: servidor OPC) podem ser negadas durante a operação.",
        action="Conferir as licenças no Central License Server e adquirir/realocar as que faltam.",
        kpis=["License Violation, xA", "Licensed OPC DA Surrogate Server Utilization, xA", "Licensed Tags Utilization, xA",
              "Central License Server, xA", "Licensed Tags Expiration, xA"]),
    "backup": dict(theme="800xA", page="riscos", crit=3, effort="baixo", maint=True,
        title="Backup do sistema atrasado ou com aviso",
        problem="têm backup do 800xA antigo ou concluído com avisos",
        impact="Em caso de falha, a recuperação volta para uma configuração desatualizada.",
        action="Rodar um backup completo agora e conferir o agendamento automático.",
        kpis=["System Backup, xA"]),
    "redundancia": dict(theme="800xA", page="riscos", crit=3, effort="médio", maint=False,
        title="Serviços sem redundância",
        problem="têm serviços do 800xA (coletor de eventos, OPC, histórico) sem servidor redundante",
        impact="Se o único servidor cair, o serviço para: perda de alarmes ou de histórico.",
        action="Configurar o segundo provedor nos grupos de serviço indicados.",
        kpis=["Event Collector Redundancy, xA", "OPC DA Redundancy, xA", "Basic History Redundancy, xA"]),
    "usuarios": dict(theme="Segurança", page="riscos", crit=2, effort="baixo", maint=True,
        title="Usuários inconsistentes no 800xA",
        problem="têm usuários ou grupos do 800xA que não existem mais no domínio",
        impact="Contas órfãs dificultam a auditoria e podem manter acessos indevidos.",
        action="Remover do User Structure os usuários que não existem no domínio.",
        kpis=["User Structure, xA"]),
    "antimalware": dict(theme="Segurança", page="riscos", crit=3, effort="baixo", maint=True,
        title="Antivírus ausente ou desatualizado",
        problem="estão sem antivírus reconhecido ou com vacinas desatualizadas",
        impact="Máquinas sem proteção atualizada são a principal porta de entrada de malware na rede de controle.",
        action="Instalar/atualizar o antivírus homologado e liberar a atualização das vacinas.",
        kpis=["Installed Antimalware", "Antimalware Update Status"]),
    "sec_auditoria": dict(theme="Segurança", page="riscos", crit=2, effort="baixo", maint=False,
        title="Auditoria de segurança desligada",
        problem="não registram eventos de segurança (logon, alteração de contas e de políticas)",
        impact="Sem auditoria não é possível investigar um incidente nem cumprir a IEC 62443.",
        action="Aplicar a GPO de auditoria recomendada pela ABB.",
        pattern=r"^Audit "),
    "sec_contas": dict(theme="Segurança", page="riscos", crit=3, effort="baixo", maint=False,
        title="Política de senhas e contas fraca",
        problem="têm política de senha, contas administrativas ou direitos de usuário fora do recomendado",
        impact="Senhas fracas e administradores em excesso facilitam acesso indevido.",
        action="Aplicar a GPO de contas e senhas da ABB e revisar o grupo Administradores.",
        pattern=r"(password|Password|^Accounts|^Administrators$|^Interactive logon|^Enumerate|convenience PIN|"
                r"Password Manager|Require a password|^Shut down the system|^Deny |^Allow log on|trusted for delegation|"
                r"^Add workstations|^Backup files|^Change the|^Create a pagefile|^Debug programs|^Force shutdown|"
                r"^Impersonate|^Log on as|^Enforce user logon|^Maximum (lifetime|tolerance))"),
    "sec_remoto": dict(theme="Segurança", page="riscos", crit=3, effort="baixo", maint=False,
        title="Acesso remoto inseguro",
        problem="permitem acesso remoto (WinRM/Área de Trabalho Remota) sem criptografia ou com redirecionamento de dispositivos",
        impact="Credenciais e arquivos podem trafegar sem proteção e pendrives/clipboard viram vetor de ataque.",
        action="Bloquear redirecionamento de unidades e clipboard e exigir criptografia no RDP e no WinRM.",
        pattern=r"(WinRM|redirection|Do not allow passwords to be saved|client connection encryption|Remote Assistance|"
                r"secure RPC|Do not allow supported Plug)"),
    "sec_protocolos": dict(theme="Segurança", page="riscos", crit=3, effort="baixo", maint=False,
        title="Protocolos de rede inseguros",
        problem="aceitam protocolos ou acessos anônimos inseguros (SAM anônimo, LDAP sem assinatura, Digest, convidado)",
        impact="Permitem enumerar contas e capturar credenciais na rede.",
        action="Aplicar a GPO de segurança de rede da ABB (assinatura LDAP/SMB, bloqueio de acesso anônimo).",
        pattern=r"(^Network access|^Network security|^Domain member|^Domain controller|^Microsoft network|^Collection:|"
                r"Hardened UNC|insecure guest|Digest|Basic authentication|Internet Connection Sharing|anti-spoofing|"
                r"open hotspots|indexing of encrypted|Restrict Internet communication)"),
    "sec_firewall": dict(theme="Segurança", page="riscos", crit=3, effort="médio", maint=False,
        title="Firewall do Windows incompleto",
        problem="estão com perfis do firewall do Windows desligados ou sem proteger todas as conexões",
        impact="Portas abertas ficam expostas a qualquer máquina da rede.",
        action="Ativar os perfis de domínio, privado e público do firewall com as regras do 800xA.",
        pattern=r"(Profile Settings|Windows Firewall|^Rules$|^Profiles$)"),
    "sec_sistema": dict(theme="Segurança", page="riscos", crit=2, effort="baixo", maint=False,
        title="Endurecimento (hardening) do Windows incompleto",
        problem="não têm as proteções de sistema recomendadas (AutoRun, DEP, drivers de boot, recursos de consumidor)",
        impact="Aumenta a chance de execução de código malicioso a partir de mídias ou da internet.",
        action="Aplicar a GPO de hardening de sistema da ABB.",
        pattern=r".*"),  # resto de Security/Policy Settings
    "sec_comunicacao": dict(theme="Segurança", page="riscos", crit=1, effort="médio", maint=False,
        title="Portas e compartilhamentos abertos",
        problem="têm portas, conexões ou compartilhamentos de rede para revisar",
        impact="Cada porta ou compartilhamento aberto é um caminho possível para ataque.",
        action="Fechar portas e compartilhamentos que o 800xA não usa.",
        kpis=["Network Communication", "Network Shares", "Active Ports (state Established)", "Open Ports (state Listening)",
              "Connection closed at local endpoint (state Time_wait)", "Connection closed at remote endpoint (state Close_Wait)",
              "Open Ports (state Other)", "Service Auto-start", "Group Policy Applied"]),
    # ---------------- atualizações ----------------
    "patches": dict(theme="Atualizações", page="atualizacoes", crit=3, effort="médio", maint=False,
        title="Patches de segurança atrasados",
        problem="estão sem patches de segurança recentes ou sem data de instalação conhecida",
        impact="Vulnerabilidades já conhecidas continuam abertas.",
        action="Aplicar os patches qualificados pela ABB para a versão do 800xA (lista mensal de compatibilidade).",
        kpis=["Last Security Patch Installation, xA", "Last Security Patch Installation", "Security Patch Status, xA",
              "Security Patch Status"]),
    "windows_update": dict(theme="Atualizações", page="atualizacoes", crit=2, effort="baixo", maint=False,
        title="Windows Update mal configurado",
        problem="estão com o serviço Windows Update desativado ou configurado fora do padrão WSUS",
        impact="As máquinas não recebem patches de forma controlada.",
        action="Configurar o Windows Update como cliente WSUS em modo manual, conforme a ABB.",
        kpis=["Windows Update, xA"]),
    "so_obsoleto": dict(theme="Atualizações", page="atualizacoes", crit=3, effort="alto", maint=False,
        title="Windows fora da versão suportada",
        problem="rodam uma versão do Windows não homologada para o 800xA ou sem data de suporte",
        impact="Sistema operacional sem suporte não recebe correções de segurança.",
        action="Planejar a migração para a versão de Windows homologada (ex.: LTSC) junto com a atualização do 800xA.",
        kpis=["Operating System, xA", "Windows OS Lifecycle"]),
    "rollups": dict(theme="Atualizações", page="atualizacoes", crit=2, effort="médio", maint=False,
        title="Rollups do 800xA pendentes",
        problem="têm pacotes de correção (rollups) do 800xA disponíveis e não instalados",
        impact="Correções de falhas conhecidas do 800xA não estão aplicadas.",
        action="Planejar a instalação dos rollups numa parada programada, começando pelos servidores.",
        kpis=["ABB Software Rollups, xA"]),
    "consistencia": dict(theme="Atualizações", page="atualizacoes", crit=2, effort="médio", maint=False,
        title="Versões de software ABB inconsistentes",
        problem="têm versões de software ABB diferentes das esperadas para o sistema",
        impact="Versões misturadas entre nós causam erros difíceis de diagnosticar.",
        action="Alinhar as versões instaladas com a lista do sistema.",
        kpis=["ABB Software Consistency, xA"]),
    "terceiros": dict(theme="Atualizações", page="atualizacoes", crit=1, effort="baixo", maint=False,
        title="Software de terceiros fora da versão homologada",
        problem="têm software de terceiros (leitor de PDF, navegador, etc.) fora da versão homologada",
        impact="Versões antigas de terceiros são porta de entrada comum para vulnerabilidades.",
        action="Atualizar ou remover os softwares de terceiros indicados.",
        kpis=["Third-Party Software, xA", "Third-party software", "Third-party software list", "Auto starting software"]),
    "robustez_ctrl": dict(theme="Atualizações", page="atualizacoes", crit=2, effort="alto", maint=False,
        title="Controladores com upgrade de hardware disponível",
        problem="são controladores com revisão de hardware antiga e upgrade de robustez disponível",
        impact="Revisões antigas têm falhas corrigidas nas revisões novas; o risco cresce com a idade do equipamento.",
        action="Incluir a troca/upgrade desses controladores no plano de modernização.",
        kpis=["Robustness Upgrade, AC8M"]),
    "firmware": dict(theme="Atualizações", page="atualizacoes", crit=1, effort="médio", maint=False,
        title="Firmware e versões de plataforma",
        problem="têm firmware/BIOS ou versão de plataforma para revisar",
        impact="Firmware antigo pode ter falhas de estabilidade e segurança.",
        action="Comparar o firmware com a última versão homologada pelo fabricante.",
        kpis=["Computer Firmware Version", "ESX(i) Software Version, ESXi"]),
}

# grupo genérico por tema, para KPIs não catalogados
FALLBACK = {t: dict(theme=t, page="riscos" if t == "Segurança" else ("atualizacoes" if t == "Atualizações" else "saude"),
                    crit=1, effort="médio", maint=False, title=f"Outros alertas – {t}",
                    problem=f"têm outros alertas de {t.lower()}", impact="Ver os detalhes técnicos.",
                    action="Analisar os KPIs listados nos detalhes.") for t in THEMES}

_EXACT = {k: g for g, meta in GROUPS.items() for k in meta.get("kpis", [])}
_PATTERN_ORDER = ["virtualizacao", "sec_auditoria", "sec_remoto", "sec_firewall", "sec_protocolos", "sec_contas"]


def theme_of(kpi: str, L2: str | None, L3: str | None, L4: str | None) -> str:
    g = group_of(kpi, L2, L3, L4)
    return GROUPS[g]["theme"] if g in GROUPS else FALLBACK[g.split(":", 1)[1]]["theme"]


def _theme_by_hierarchy(kpi: str, L2, L3, L4) -> str:
    L2, L3, L4 = (L2 or ""), (L3 or ""), (L4 or "")
    if L2 == "Software" or L3 == "Software":
        return "Atualizações"
    if L2 == "Security":
        return "Segurança"
    if "Control" in L3:
        return "Controladores"
    if "Virtual" in L3 or kpi.endswith(("VMw", "ESXi")):
        return "Virtualização"
    if "Domain" in L3 or "Network" in L4 or "Network" in L3:
        return "Rede e domínio"
    if "System Applications" in L3 or "Applications" in L4:
        return "800xA"
    if "Windows System" in L4:
        return "Sistema operacional"
    return "Infraestrutura"


def group_of(kpi: str, L2=None, L3=None, L4=None) -> str:
    """Devolve a chave do grupo (causa) de um KPI. Fallback: 'outros:<tema>'."""
    L2, L3, L4 = (x if isinstance(x, str) else None for x in (L2, L3, L4))
    if kpi in _EXACT:
        return _EXACT[kpi]
    for g in _PATTERN_ORDER:
        if g.startswith("sec_") and (L2 or "Security") != "Security":
            continue
        if re.search(GROUPS[g]["pattern"], kpi):
            return g
    if (L2 or "") == "Security" and (L3 or "") == "Policy Settings":
        return "sec_sistema"
    return "outros:" + _theme_by_hierarchy(kpi, L2, L3, L4)


def meta(group: str) -> dict:
    if group in GROUPS:
        return GROUPS[group]
    return FALLBACK[group.split(":", 1)[1]]


SEVERITY_WEIGHT = {"Error": 3.0, "Warning": 1.5, "Uncertain": 0.5}
LEVELS = [(40, "crítica"), (20, "alta"), (9, "média"), (0, "baixa")]


def level_of(score: float) -> str:
    for thr, name in LEVELS:
        if score >= thr:
            return name
    return "baixa"
