"""Built-in project templates (ready to use in every workspace).

Each item: title, day offset from the project start, priority, optional checklist.
"""

BUILTIN_TEMPLATES: list[dict] = [
    {
        "key": "abertura-loja",
        "name": "Abertura de loja",
        "description": "Do contrato à inauguração: alvará, equipe, layout e estoque.",
        "color": "#F97316",
        "items": [
            {"title": "Assinar contrato de locação", "offset_days": 0, "priority": "HIGH",
             "checklist": ["Vistoria do imóvel", "Revisar cláusulas", "Assinar contrato"]},
            {"title": "Obter alvará de funcionamento", "offset_days": 3, "priority": "HIGH",
             "checklist": ["Consulta de viabilidade", "Separar documentos", "Protocolar na prefeitura"]},
            {"title": "Contratar e treinar a equipe", "offset_days": 7, "priority": "MEDIUM",
             "checklist": ["Publicar vagas", "Entrevistas", "Treinamento"]},
            {"title": "Montar layout e comunicação visual", "offset_days": 10, "priority": "MEDIUM",
             "checklist": ["Projeto de layout", "Fachada", "Sinalização interna"]},
            {"title": "Abastecer o estoque inicial", "offset_days": 14, "priority": "MEDIUM",
             "checklist": ["Lista de produtos", "Pedido aos fornecedores", "Conferência de entrega"]},
            {"title": "Inauguração", "offset_days": 21, "priority": "URGENT",
             "checklist": ["Divulgação", "Convites", "Checklist do dia"]},
        ],
    },
    {
        "key": "onboarding",
        "name": "Integração de novo colaborador",
        "description": "Primeiro dia, treinamentos e acompanhamento até os 30 dias.",
        "color": "#6366F1",
        "items": [
            {"title": "Preparar acessos e equipamentos", "offset_days": 0, "priority": "HIGH",
             "checklist": ["E-mail e sistemas", "Computador/celular", "Crachá"]},
            {"title": "Apresentação à equipe e à empresa", "offset_days": 1, "priority": "MEDIUM", "checklist": []},
            {"title": "Treinamento das ferramentas e processos", "offset_days": 2, "priority": "MEDIUM",
             "checklist": ["Sistemas internos", "Processos da área", "Políticas da empresa"]},
            {"title": "Acompanhamento da primeira semana", "offset_days": 7, "priority": "MEDIUM", "checklist": []},
            {"title": "Avaliação de 30 dias", "offset_days": 30, "priority": "HIGH",
             "checklist": ["Feedback do gestor", "Feedback do colaborador", "Plano de desenvolvimento"]},
        ],
    },
    {
        "key": "evento",
        "name": "Evento",
        "description": "Planejamento, fornecedores, divulgação, o dia e a prestação de contas.",
        "color": "#EC4899",
        "items": [
            {"title": "Definir data, local e orçamento", "offset_days": 0, "priority": "HIGH", "checklist": []},
            {"title": "Fechar fornecedores", "offset_days": 7, "priority": "HIGH",
             "checklist": ["Buffet", "Som e iluminação", "Decoração"]},
            {"title": "Divulgação e convites", "offset_days": 14, "priority": "MEDIUM", "checklist": []},
            {"title": "Confirmar presenças", "offset_days": 21, "priority": "MEDIUM", "checklist": []},
            {"title": "Montagem e checklist do dia", "offset_days": 27, "priority": "URGENT",
             "checklist": ["Credenciamento", "Equipe de apoio", "Materiais"]},
            {"title": "Pós-evento e prestação de contas", "offset_days": 30, "priority": "MEDIUM", "checklist": []},
        ],
    },
    {
        "key": "campanha",
        "name": "Lançamento de campanha",
        "description": "Briefing, criação, aprovação, lançamento e resultados.",
        "color": "#22C55E",
        "items": [
            {"title": "Briefing e objetivos", "offset_days": 0, "priority": "HIGH", "checklist": []},
            {"title": "Criação das peças", "offset_days": 5, "priority": "MEDIUM",
             "checklist": ["Textos", "Imagens", "Vídeo"]},
            {"title": "Aprovação", "offset_days": 8, "priority": "HIGH", "checklist": []},
            {"title": "Configurar canais e anúncios", "offset_days": 10, "priority": "MEDIUM", "checklist": []},
            {"title": "Lançamento", "offset_days": 12, "priority": "URGENT", "checklist": []},
            {"title": "Relatório de resultados", "offset_days": 19, "priority": "MEDIUM", "checklist": []},
        ],
    },
    {
        "key": "fechamento-mensal",
        "name": "Fechamento mensal",
        "description": "Rotina financeira do mês: conciliação, folha, impostos e relatório.",
        "color": "#0EA5E9",
        "items": [
            {"title": "Conciliação bancária", "offset_days": 0, "priority": "HIGH", "checklist": []},
            {"title": "Conferir contas a pagar e a receber", "offset_days": 1, "priority": "MEDIUM", "checklist": []},
            {"title": "Folha de pagamento", "offset_days": 2, "priority": "HIGH", "checklist": []},
            {"title": "Impostos e guias", "offset_days": 3, "priority": "URGENT", "checklist": []},
            {"title": "Relatório gerencial do mês", "offset_days": 5, "priority": "MEDIUM", "checklist": []},
        ],
    },
]


# Single-task templates (kind TASK): the one item is created relative to "today".
BUILTIN_TASK_TEMPLATES: list[dict] = [
    {
        "key": "tarefa-reuniao",
        "name": "Reunião",
        "description": "Pauta, convite, ata e próximos passos.",
        "color": "#6366F1",
        "items": [
            {"title": "Reunião", "offset_days": 2, "priority": "MEDIUM",
             "checklist": ["Definir pauta", "Enviar convite", "Registrar ata", "Distribuir próximos passos"],
             "required_checklist": ["Registrar ata"]},
        ],
    },
    {
        "key": "tarefa-visita-cliente",
        "name": "Visita a cliente",
        "description": "Agendar, preparar material, visitar e registrar o retorno.",
        "color": "#22C55E",
        "items": [
            {"title": "Visita a cliente", "offset_days": 3, "priority": "HIGH",
             "checklist": ["Confirmar horário", "Preparar apresentação", "Registrar retorno no PULSE"],
             "required_checklist": ["Registrar retorno no PULSE"]},
        ],
    },
    {
        "key": "tarefa-pagamento",
        "name": "Pagamento de fornecedor",
        "description": "Conferir nota, aprovar, pagar e arquivar o comprovante.",
        "color": "#0EA5E9",
        "items": [
            {"title": "Pagamento de fornecedor", "offset_days": 1, "priority": "HIGH",
             "checklist": ["Conferir nota fiscal", "Aprovação do gestor", "Efetuar pagamento", "Anexar comprovante"],
             "required_checklist": ["Aprovação do gestor", "Anexar comprovante"],
             "requires_approval": True},
        ],
    },
]
