"""Playbook de execução: COMO fazer cada ação do roadmap.

Para cada causa (grupo do catálogo): responsável, se precisa de janela/parada e o passo a passo.
Os passos são genéricos para o 800xA; o roadmap acrescenta o contexto do cliente (ativos, ordem,
recomendações do relatório Word da ABB).
"""

OWNERS = {"ti": "TI/OT do cliente", "abb": "Engenharia ABB", "ambos": "Cliente + ABB", "seg": "Segurança/TI do cliente"}
WINDOWS = {"sem": "sem parada", "reinicio": "janela com reinício (um nó por vez)", "parada": "parada programada"}

PLAYBOOK = {
    "disco": dict(owner="ti", window="sem", steps=[
        "Nos ativos listados, rode a Limpeza de Disco (cleanmgr) e apague temporários, dumps e logs antigos.",
        "Mova backups e exportações antigas para um servidor de arquivos ou mídia externa.",
        "Se o histórico do 800xA estiver no C:, avalie movê-lo para um volume de dados.",
        "Se o uso continuar acima de 75%, programe a ampliação do disco (VM) ou troca do disco.",
        "Confirme na próxima coleta que o uso ficou abaixo do limite."]),
    "eventos_log": dict(owner="ambos", window="sem", steps=[
        "Abra os detalhes técnicos e liste os eventos por tipo (Critical primeiro) e por máquina.",
        "Evento 41 (Kernel-Power): verifique alimentação/UPS e desligamentos forçados da máquina.",
        "Erros de driver (ex.: nvlddmkm): atualize o driver para a versão homologada pela ABB.",
        "Erros de serviço (7000/7031/7034): veja qual serviço falhou e trate junto com 'Serviços parados'.",
        "Acompanhe se a contagem cai na próxima coleta; persistindo, abra chamado ABB com os logs."]),
    "servicos": dict(owner="ti", window="sem", steps=[
        "Em services.msc, localize os serviços listados nos detalhes técnicos.",
        "Ajuste o tipo de inicialização para o padrão ABB (normalmente Automático) e inicie o serviço.",
        "Se o serviço parar de novo, verifique o log de eventos do serviço e a conta de execução.",
        "Registre a correção e confira na próxima coleta."]),
    "tempo": dict(owner="ambos", window="sem", steps=[
        "Defina uma única fonte de tempo para o sistema (servidor de tempo do 800xA ou SNTP do domínio).",
        "Nos nós com sincronização dupla, desative a fonte extra (ex.: Windows Time quando o 800xA Time Service está ativo).",
        "Nos controladores AC 800M sem sincronismo, configure o protocolo (SNTP/CNCP) no Control Builder.",
        "Confirme o desvio (< 1 s) e a qualidade de tempo (TQ) nos controladores."]),
    "dns": dict(owner="ti", window="sem", steps=[
        "Nas placas de rede listadas, configure DNS preferencial e alternativo conforme o documento de rede do 800xA.",
        "Desmarque 'Registrar endereços desta conexão no DNS' nas redes de controle/RNRP, se for o padrão do projeto.",
        "Teste a resolução de nomes (nslookup) de cada nó para os servidores 800xA.",
        "Rode ipconfig /flushdns e /registerdns e confira na próxima coleta."]),
    "rnrp": dict(owner="ambos", window="sem", steps=[
        "Abra o log RNRP (detalhes técnicos) e identifique área e caminho que caíram (path 0 ou 1).",
        "Inspecione cabos, conectores e portas do switch desse caminho; verifique erros na porta do switch.",
        "Confira se as placas primária e secundária estão na rede correta e com o mesmo padrão de configuração.",
        "Após corrigir, monitore o log RNRP por alguns dias para confirmar que não há novas quedas."]),
    "pacotes": dict(owner="ti", window="sem", steps=[
        "Identifique a placa com erros/descartes nos detalhes técnicos.",
        "Troque o cabo de rede e teste outra porta do switch.",
        "Verifique duplex/velocidade e atualize o driver da placa para a versão homologada."]),
    "rede_config": dict(owner="ti", window="reinicio", steps=[
        "Compare a configuração das placas listadas com o padrão do documento 'System 800xA Network Configuration'.",
        "Ajuste NetBIOS, ordem de vínculo, RSS e máscara conforme o padrão.",
        "Aplique em um nó piloto, reinicie se necessário, valide a comunicação e repita nos demais."]),
    "rede_energia": dict(owner="ti", window="sem", steps=[
        "Em Gerenciador de Dispositivos > placa de rede > Gerenciamento de Energia, desmarque 'Permitir que o computador desligue este dispositivo'.",
        "Repita em todas as placas listadas (primária e secundária).",
        "Considere aplicar via GPO para padronizar."]),
    "recursos": dict(owner="ti", window="sem", steps=[
        "Identifique os processos que mais consomem CPU/memória (Gerenciador de Tarefas/Resource Monitor).",
        "Remova softwares não homologados e programas de auto-start desnecessários.",
        "Se o consumo continuar alto, aumente a memória da VM/máquina ou redistribua funções."]),
    "ctrl_carga": dict(owner="abb", window="parada", steps=[
        "No Control Builder, verifique a carga por tarefa e o tempo de ciclo das aplicações do controlador.",
        "Aumente o intervalo das tarefas que não precisam de ciclo rápido ou mova aplicações para outro controlador.",
        "Avalie a troca por um processador de maior capacidade (ex.: linha PM89x) se a carga seguir acima de 70%.",
        "Faça as alterações em parada programada, com backup da aplicação."]),
    "licenca": dict(owner="abb", window="sem", steps=[
        "No Central License Server, verifique quais funções (ex.: 800_OPC_SRVR) estão sem quantidade.",
        "Compare as licenças compradas com o uso real (clientes OPC, tags).",
        "Solicite à ABB a ampliação ou realocação das licenças faltantes.",
        "Após instalar as licenças, confirme que não há novas violações no log."]),
    "backup": dict(owner="ti", window="sem", steps=[
        "Execute agora um backup completo do 800xA (Backup/Restore) e confirme que terminou sem avisos.",
        "Confira o agendamento automático (frequência e destino) e o espaço do destino.",
        "Copie o backup para fora do servidor (outra mídia/local).",
        "Teste a restauração em ambiente de teste pelo menos uma vez por ano."]),
    "redundancia": dict(owner="abb", window="reinicio", steps=[
        "No Service Structure, identifique os grupos de serviço com um único provedor (detalhes técnicos).",
        "Adicione o provedor redundante no segundo servidor de cada grupo.",
        "Teste o failover desligando o provedor principal em horário controlado."]),
    "dominio": dict(owner="ti", window="sem", steps=[
        "Em cada controlador de domínio, rode 'dcdiag' como administrador e anote os testes que falharam.",
        "Configure o Catálogo Global em todos os DCs e confira a distribuição das funções FSMO.",
        "Verifique a replicação SYSVOL e repita o dcdiag até não haver falhas."]),
    "sid": dict(owner="ti", window="parada", steps=[
        "Identifique as máquinas com SID repetido (detalhes técnicos).",
        "Planeje reinstalar ou aplicar sysprep nessas máquinas, uma por vez, com backup.",
        "Reingressar no domínio e reinstalar/validar o nó 800xA."]),
    "usuarios": dict(owner="ti", window="sem", steps=[
        "No User Structure do 800xA, liste os usuários/grupos marcados como inconsistentes.",
        "Remova os que não existem mais no domínio e ajuste os grupos de acesso.",
        "Documente quem tem acesso de engenharia/administração."]),
    "antimalware": dict(owner="seg", window="sem", steps=[
        "Instale o antivírus homologado pela ABB nas máquinas sem proteção.",
        "Libere a atualização das vacinas (servidor de distribuição interno) e confirme a data das definições.",
        "Garanta as exclusões recomendadas pela ABB para pastas do 800xA."]),
    "sec_auditoria": dict(owner="seg", window="reinicio", steps=[
        "Aplique a GPO de auditoria recomendada pela ABB (logon, contas, alteração de políticas).",
        "Rode 'gpupdate /force' e confira com 'auditpol /get /category:*'.",
        "Garanta espaço e retenção do log de Segurança."]),
    "sec_contas": dict(owner="seg", window="reinicio", steps=[
        "Aplique a GPO de contas e senhas (tamanho/idade mínima, histórico, complexidade).",
        "Revise o grupo Administradores local: remova contas que não precisam ser administradoras.",
        "Revise os direitos de usuário (logon local/remoto, desligar o sistema) conforme o guia de segurança ABB."]),
    "sec_remoto": dict(owner="seg", window="reinicio", steps=[
        "Na GPO de Área de Trabalho Remota, bloqueie redirecionamento de unidades e área de transferência.",
        "Exija nível de criptografia alto no RDP.",
        "No WinRM, desative autenticação Basic e tráfego não criptografado."]),
    "sec_protocolos": dict(owner="seg", window="reinicio", steps=[
        "Bloqueie enumeração anônima de contas SAM e compartilhamentos.",
        "Exija assinatura LDAP e SMB e desative Digest e logon de convidado inseguro.",
        "Aplique em um nó piloto, valide a comunicação do 800xA e então em todos."]),
    "sec_firewall": dict(owner="seg", window="reinicio", steps=[
        "Ative os perfis de domínio, privado e público do Firewall do Windows.",
        "Importe as regras de firewall do 800xA (ferramenta de configuração de segurança ABB).",
        "Valide a comunicação entre nós antes de aplicar em todos."]),
    "sec_sistema": dict(owner="seg", window="reinicio", steps=[
        "Aplique a GPO de hardening de sistema da ABB (AutoRun desligado, DEP, política de drivers de boot).",
        "Rode 'gpupdate /force' e reinicie fora do horário crítico.",
        "Confira com a próxima coleta do MCS."]),
    "patches": dict(owner="ambos", window="reinicio", steps=[
        "Baixe a lista de patches qualificados pela ABB para a sua versão do 800xA.",
        "Aprove somente esses patches no WSUS.",
        "Instale primeiro em um cliente, depois nos servidores redundantes um de cada vez (nunca o par ao mesmo tempo).",
        "Confira a data do último patch na próxima coleta."]),
    "windows_update": dict(owner="ti", window="sem", steps=[
        "Configure os nós como clientes WSUS com instalação manual/aprovada (não automática).",
        "Ajuste o serviço Windows Update conforme o padrão ABB (manual).",
        "Confirme que os nós aparecem no console do WSUS."]),
    "so_obsoleto": dict(owner="ambos", window="parada", steps=[
        "Liste as máquinas com Windows fora do homologado (tabela de obsolescência).",
        "Verifique na matriz de compatibilidade ABB a versão de Windows suportada pela sua versão do 800xA.",
        "Planeje a reinstalação/migração em parada programada, começando pelos clientes e depois servidores.",
        "Inclua no orçamento de modernização se exigir upgrade do 800xA."]),
    "rollups": dict(owner="abb", window="parada", steps=[
        "Confira os rollups disponíveis para cada pacote (detalhes técnicos) e as notas de liberação.",
        "Instale primeiro em ambiente de teste/cliente, depois nos servidores redundantes um de cada vez.",
        "Faça backup completo antes e valide a operação depois de cada servidor."]),
    "consistencia": dict(owner="abb", window="parada", steps=[
        "Compare as versões instaladas com a lista esperada do sistema.",
        "Reinstale/atualize os pacotes divergentes em janela programada."]),
    "terceiros": dict(owner="ti", window="sem", steps=[
        "Atualize os softwares de terceiros para a versão homologada (ex.: leitor de PDF).",
        "Remova softwares que não são necessários na rede de controle."]),
    "robustez_ctrl": dict(owner="abb", window="parada", steps=[
        "Liste os controladores com revisão antiga (tabela de obsolescência).",
        "Peça à ABB a proposta de upgrade/troca de hardware.",
        "Programe a troca em parada, começando pelos controladores redundantes (troca do backup e depois do primário)."]),
    "autostart": dict(owner="ti", window="sem", steps=[
        "Remova do Iniciar/Registro os programas não homologados listados.",
        "Confirme que só os componentes ABB e do antivírus iniciam com o Windows."]),
    "disco_saude": dict(owner="ti", window="sem", steps=[
        "Habilite o serviço de otimização de unidades e o agendamento padrão.",
        "Rode 'chkdsk /scan' nos discos listados e verifique o status SMART."]),
    "crash": dict(owner="abb", window="sem", steps=[
        "Colete os arquivos de crash/exceção e envie ao suporte ABB.",
        "Verifique se coincidem com eventos críticos do Windows na mesma data."]),
    "aplicacao_800xa": dict(owner="abb", window="sem", steps=[
        "Verifique replicação e fragmentação do Aspect Server.",
        "Confira o estado dos provedores de serviço no Service Structure."]),
}

DEFAULT = dict(owner="ambos", window="sem", steps=[
    "Abra os detalhes técnicos e confirme os ativos e KPIs afetados.",
    "Aplique a ação recomendada em um ativo piloto e valide.",
    "Repita nos demais ativos e registre a correção.",
    "Confirme o resultado na próxima coleta do MCS."])


def get(group: str) -> dict:
    g = PLAYBOOK.get(group, DEFAULT)
    return {"owner": OWNERS[g["owner"]], "window": WINDOWS[g["window"]], "window_key": g["window"], "steps": list(g["steps"])}
