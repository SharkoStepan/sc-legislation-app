CONSUMER_CLAIM = {
    "idtf": "document_type_consumer_claim",
    "title": "Претензия потребителя о недостатках товара",
    "filename": "pretenziya.docx",
    "fields": [
        {"key": "seller_name", "label": "Наименование продавца", "type": "text", "required": True},
        {"key": "seller_address", "label": "Адрес продавца", "type": "text", "required": True},
        {"key": "consumer_name", "label": "ФИО потребителя", "type": "text", "required": True},
        {"key": "consumer_address", "label": "Адрес потребителя", "type": "text", "required": True},
        {"key": "goods_name", "label": "Наименование товара", "type": "text", "required": True},
        {"key": "purchase_date", "label": "Дата покупки", "type": "date", "required": True},
        {"key": "purchase_price", "label": "Цена товара, BYN", "type": "text", "required": True},
        {"key": "defect_description", "label": "Описание недостатка", "type": "textarea", "required": True},
        {
            "key": "demand_type", "label": "Требование", "type": "select", "required": True,
            "options": [
                ("replace", "Заменить товар"),
                ("repair", "Безвозмездно устранить недостаток"),
                ("price_reduction", "Соразмерно уменьшить цену"),
                ("refund", "Расторгнуть договор и вернуть деньги"),
            ],
        },
        {"key": "deadline_days", "label": "Срок исполнения, дней", "type": "text", "required": True},
        {
            "key": "penalty_requested", "label": "Требовать неустойку", "type": "select", "required": False,
            "options": [("no", "Нет"), ("yes", "Да")],
        },
    ],
}