import re
from datetime import date
from decimal import Decimal


FIELD_LIMIT = 500
DESCRIPTION_LIMIT = 4000

CONSUMER_CLAIM = {
    "idtf": "document_type_consumer_claim",
    "title": "Претензия потребителя о недостатках товара",
    "filename": "pretenziya.docx",
    "description": "Замена, ремонт, уменьшение цены или возврат денег за товар с недостатком.",
    "fields": [
        {"key": "seller_name", "label": "Наименование продавца", "type": "text", "required": True},
        {"key": "seller_address", "label": "Адрес продавца", "type": "text", "required": True},
        {"key": "consumer_name", "label": "ФИО потребителя", "type": "text", "required": True},
        {"key": "consumer_address", "label": "Адрес потребителя", "type": "text", "required": True},
        {"key": "goods_name", "label": "Наименование товара", "type": "text", "required": True},
        {"key": "purchase_date", "label": "Дата покупки", "type": "date", "required": True},
        {"key": "purchase_price", "label": "Цена товара, BYN", "type": "text", "required": True,
         "format": "money"},
        {"key": "defect_description", "label": "Описание недостатка", "type": "textarea",
         "required": True, "limit": 2000},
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
        {"key": "claim_attachments", "label": "Приложения к претензии", "type": "text",
         "required": False},
    ],
}


def _field(key, label, kind="text", *, required=True, **details):
    return {"key": key, "label": label, "type": kind, "required": required, **details}


EMPLOYMENT_FIELDS = [
    _field("employer_name", "Наименование нанимателя"),
    _field("employee_name", "ФИО работника"),
    _field("employee_position", "Должность или профессия"),
    _field("document_date", "Дата заявления", "date"),
]

DOCUMENT_FORMS = {
    "consumer-claim": CONSUMER_CLAIM,
    "resignation": {
        "idtf": "document_type_resignation",
        "title": "Заявление об увольнении по желанию работника",
        "description": "Для трудового договора, заключённого на неопределённый срок.",
        "filename": "zayavlenie-ob-uvolnenii.docx",
        "source": ("Статья 40 Трудового кодекса Республики Беларусь",
                   "https://faolex.fao.org/docs/pdf/blr245118.pdf#page=19"),
        "help": "Укажите желаемый последний рабочий день с учётом срока письменного предупреждения нанимателя.",
        "fields": [
            *EMPLOYMENT_FIELDS,
            _field("last_working_day", "Желаемый последний рабочий день", "date"),
        ],
        "date_order": ("document_date", "last_working_day",
                       "Последний рабочий день должен быть не раньше даты заявления."),
    },
    "employment-certificate": {
        "idtf": "document_type_employment_certificate",
        "title": "Заявление о выдаче справки о работе и заработной плате",
        "description": "Запрос нанимателю сведений о должности, периоде работы и заработной плате.",
        "filename": "zayavlenie-o-spravke.docx",
        "source": ("Статья 51 Трудового кодекса Республики Беларусь",
                   "https://faolex.fao.org/docs/pdf/blr245118.pdf#page=29"),
        "fields": [
            *EMPLOYMENT_FIELDS,
            _field("salary_period", "Период для сведений о заработной плате", required=False),
        ],
    },
    "loan-receipt": {
        "idtf": "document_type_loan_receipt",
        "title": "Расписка о получении денег в долг",
        "description": "Подтверждение получения беспроцентного займа наличными в BYN между физическими лицами.",
        "filename": "dolgovaya-raspiska.docx",
        "has_addressee": False,
        "source": ("Статьи 760–763 Гражданского кодекса Республики Беларусь",
                   "https://etalonline.by/document/?regnum=HK9800218"),
        "help": "Заполняется после передачи денег. Заёмщик ставит подпись на распечатке.",
        "fields": [
            _field("borrower_name", "ФИО заёмщика"),
            _field("borrower_address", "Адрес заёмщика"),
            _field("lender_name", "ФИО заимодавца"),
            _field("lender_address", "Адрес заимодавца"),
            _field("loan_amount", "Сумма займа, BYN", format="money"),
            _field("loan_place", "Место составления"),
            _field("loan_received_date", "Дата получения денег", "date"),
            _field("loan_due_date", "Дата возврата денег", "date"),
        ],
        "date_order": ("loan_received_date", "loan_due_date",
                       "Дата возврата должна быть не раньше даты получения денег."),
    },

    "loan-agreement": {
        "idtf": "document_type_loan_agreement",
        "title": "Договор беспроцентного займа",
        "description": "Соглашение о беспроцентной передаче денег в BYN между физическими лицами.",
        "filename": "dogovor-besprocentnogo-zayma.docx",
        "has_addressee": False,
        "source": ("Статьи 760–763 Гражданского кодекса Республики Беларусь",
                   "https://etalonline.by/document/?regnum=HK9800218"),
        "help": "Укажите условия, которые стороны согласовали. Факт передачи подтверждается отдельно.",
        "section_headings": ("1. Сумма и передача займа", "2. Возврат займа", "3. Подписи сторон"),
        "fields": [
            _field("lender_name", "ФИО заимодавца"),
            _field("lender_address", "Адрес заимодавца"),
            _field("borrower_name", "ФИО заёмщика"),
            _field("borrower_address", "Адрес заёмщика"),
            _field("loan_amount", "Сумма займа, BYN", format="money"),
            _field("loan_place", "Место составления"),
            _field("loan_agreement_date", "Дата составления", "date"),
            _field("loan_due_date", "Дата возврата денег", "date"),
        ],
        "date_order": ("loan_agreement_date", "loan_due_date",
                       "Дата возврата должна быть не раньше даты составления договора."),
    },

    "apartment-rental": {
        "idtf": "document_type_apartment_rental",
        "title": "Договор найма квартиры",
        "description": "Наём квартиры частного жилищного фонда между физическими лицами.",
        "filename": "dogovor-naima-kvartiry.docx",
        "has_addressee": False,
        "source": (
            "Бланк формы по приложению 1 к постановлению Совмина Республики Беларусь № 1191",
            "https://papira.by/samples/dogovor-arendy-kvartiry/template.pdf",
        ),
        "help": "Для квартиры частного жилищного фонда. До передачи жилья договор нужно зарегистрировать.",
        "section_headings": (
            "Предмет договора",
            "Права и обязанности нанимателя",
            "Права и обязанности наймодателя",
            "Ответственность сторон",
            "Вступление в силу договора",
            "Изменение и прекращение договора",
            "Прочие условия",
            "Отметка о регистрации",
        ),
        "fields": [
            _field("rental_landlord_name", "ФИО собственника"),
            _field("rental_landlord_document", "Документ собственника, дата и орган выдачи"),
            _field("rental_landlord_id", "Идентификационный номер собственника"),
            _field("rental_tenant_name", "ФИО нанимателя"),
            _field("rental_tenant_document", "Документ нанимателя, дата и орган выдачи"),
            _field("rental_tenant_id", "Идентификационный номер нанимателя"),
            _field("rental_tenant_birth_date", "Дата рождения нанимателя", "date"),
            _field("rental_place", "Место составления"),
            _field("rental_signing_date", "Дата подписания", "date"),
            _field("rental_handover_date", "Дата фактической передачи квартиры", "date"),
            _field("rental_term", "Срок найма",
                   help="Например, с 01.01.2027 по 31.12.2027 или без указания срока."),
            _field("rental_address", "Адрес квартиры",
                   help="Укажите населённый пункт, улицу, дом, корпус при наличии и номер квартиры."),
            _field("rental_area", "Общая площадь квартиры, м²", format="area"),
            _field("rental_characteristics", "Характеристики квартиры", "textarea", limit=1600,
                   help="Укажите этаж и этажность, материал стен, инженерное оснащение, комнаты и их площадь, кухню, санузел, подсобные помещения и наличие балкона или лоджии."),
            _field("rental_title_details", "Сведения о праве собственности",
                   help="Укажите реквизиты документа о праве собственности."),
            _field("rental_household", "Члены семьи нанимателя", "textarea", required=False, blank_text="____________________", limit=1200,
                   help="По каждому члену семьи укажите ФИО, идентификационный номер, дату рождения и родство."),
            _field("rental_existing_residents", "Лица, постоянно проживающие в квартире", "textarea", required=False, blank_text="____________________", limit=1200,
                   help="Укажите ФИО и даты рождения постоянно проживающих."),
            _field("rental_inventory", "Имущество, передаваемое с квартирой", "textarea", required=False, blank_text="____________________", limit=1600),
            _field("rental_services", "Дополнительные услуги наймодателя", "textarea", required=False, blank_text="____________________", limit=1000),
            _field("rental_amount", "Ежемесячная плата за наём, BYN", format="money"),
            _field("rental_payment_terms", "Сроки и способ внесения платы"),
            _field("rental_utility_terms", "Порядок оплаты коммунальных услуг", "textarea", limit=1200,
                   help="Укажите, кто и в какие сроки платит ЖКУ и связанные платежи."),
            _field("rental_extra_terms", "Дополнительные условия", "textarea", required=False, blank_text="____________________", limit=1600),
        ],
        "date_order": ("rental_signing_date", "rental_handover_date",
                       "Дата передачи квартиры должна быть не раньше даты подписания договора."),
    },
    "citizen-appeal": {
        "idtf": "document_type_citizen_appeal",
        "title": "Письменное обращение гражданина",
        "description": "Бумажное обращение гражданина в государственный орган или организацию.",
        "filename": "pismennoe-obrashchenie.docx",
        "source": ("Закон Республики Беларусь «Об обращениях граждан и юридических лиц»",
                   "https://nalog.gov.by/appeal/"),
        "fields": [
            _field("appeal_recipient", "Организация или должностное лицо"),
            _field("appeal_sender", "Фамилия, имя и отчество заявителя (при наличии)"),
            _field("appeal_address", "Адрес проживания или пребывания заявителя"),
            _field("appeal_details", "Суть обращения", "textarea", limit=2000),
            _field("appeal_request", "Что вы просите сделать", "textarea", limit=1000),
            _field("appeal_previous", "Результаты предыдущего рассмотрения, если обращались ранее",
                   "textarea", required=False, limit=1000),
            _field("appeal_attachments", "Перечень прилагаемых документов", required=False),
            _field("document_date", "Дата обращения", "date"),
        ],
    },
    "sale-agreement": {
        "idtf": "document_type_private_sale",
        "title": "Договор купли-продажи вещи",
        "description": "Продажа телефона, велосипеда, мебели или другой обычной вещи между физическими лицами.",
        "filename": "dogovor-kupli-prodazhi-veshchi.docx",
        "source": ("Гражданский кодекс Республики Беларусь, ст. 424–425 и 455",
                   "https://etalonline.by/document/?regnum=HK9800218"),
        "help": "Укажите признаки, по которым можно отличить вещь от другой, и известные недостатки. Форма рассчитана на продажу обычной движимой вещи.",
        "has_addressee": False,
        "section_headings": ("1. Предмет и состояние вещи", "2. Цена и передача", "3. Подписи сторон"),
        "fields": [
            _field("person_seller", "ФИО и адрес продавца"),
            _field("person_buyer", "ФИО и адрес покупателя"),
            _field("sale_place", "Место составления"),
            _field("sale_date", "Дата договора", "date"),
            _field("sale_item", "Что продаётся (название, модель, номер при наличии, комплект)", "textarea", limit=1400),
            _field("sale_condition", "Состояние и известные недостатки", "textarea", limit=1400),
            _field("sale_price", "Цена, BYN", format="money"),
            _field("sale_terms", "Когда и как оплачивается и передаётся вещь", "textarea", limit=1400),
        ],
    },
    "services-agreement": {
        "idtf": "document_type_paid_services",
        "title": "Договор возмездного оказания услуг",
        "description": "Письменное соглашение с исполнителем об объёме услуг, сроке, цене и расчёте.",
        "filename": "dogovor-okazaniya-uslug.docx",
        "source": ("Гражданский кодекс Республики Беларусь, ст. 733–735",
                   "https://etalonline.by/document/?regnum=HK9800218"),
        "help": "Опишите конкретные услуги и способ подтвердить их выполнение. Для работ с отдельным материальным результатом подберите договор подряда.",
        "has_addressee": False,
        "section_headings": ("1. Услуги и срок", "2. Цена и расчёт", "3. Подписи сторон"),
        "date_order": ("service_signing_date", "service_due_date",
                       "Срок оказания должен быть не раньше даты договора."),
        "fields": [
            _field("service_customer", "ФИО или наименование и адрес заказчика"),
            _field("service_provider", "ФИО или наименование и адрес исполнителя"),
            _field("service_place", "Место составления"),
            _field("service_signing_date", "Дата договора", "date"),
            _field("service_scope", "Какие услуги, где и в каком объёме", "textarea", limit=1400),
            _field("service_due_date", "Срок оказания", "date"),
            _field("service_price", "Цена, BYN", format="money"),
            _field("service_payment", "Срок и способ оплаты", "textarea", limit=1400),
            _field("service_confirmation", "Как стороны подтверждают оказание услуг", "textarea", limit=1400),
        ],
    },
    "equipment-rental": {
        "idtf": "document_type_movable_lease",
        "title": "Договор аренды вещи",
        "description": "Передача инструмента, оборудования или инвентаря во временное пользование за плату между физическими лицами.",
        "filename": "dogovor-arendy-veshchi.docx",
        "source": ("Гражданский кодекс Республики Беларусь, ст. 577–578, 585 и 593",
                   "https://etalonline.by/document/?regnum=HK9800218"),
        "help": "Укажите модель, серийный номер, комплектность и состояние. Форма рассчитана на обычную движимую вещь.",
        "has_addressee": False,
        "section_headings": ("1. Вещь и срок аренды", "2. Оплата и возврат", "3. Подписи сторон"),
        "date_order": ("equipment_start", "equipment_end",
                       "Дата окончания аренды должна быть не раньше даты её начала."),
        "fields": [
            _field("equipment_owner", "ФИО и адрес арендодателя"),
            _field("equipment_tenant", "ФИО и адрес арендатора"),
            _field("equipment_place", "Место составления"),
            _field("equipment_signed", "Дата договора", "date"),
            _field("equipment_item", "Вещь (название, модель, номер, комплект и состояние)", "textarea", limit=1400),
            _field("equipment_start", "Дата начала аренды", "date"),
            _field("equipment_end", "Дата окончания аренды", "date"),
            _field("equipment_price", "Плата за весь срок, BYN", format="money"),
            _field("equipment_terms", "Срок и способ оплаты, место и порядок передачи и возврата", "textarea", limit=1400),
        ],
    },
    "apartment-handover": {
        "idtf": "document_type_apartment_handover",
        "title": "Акт приёма-передачи квартиры",
        "description": "Фиксация состояния квартиры, вещей, ключей и показаний счётчиков при заселении или выезде.",
        "filename": "akt-priema-peredachi-kvartiry.docx",
        "source": ("Форма договора найма, приложение 1 к постановлению Совмина № 1191",
                   "https://papira.by/samples/dogovor-arendy-kvartiry/template.pdf"),
        "help": "Укажите, кто и кому передаёт квартиру. При выезде роли передающего и принимающего меняются.",
        "has_addressee": False,
        "section_headings": ("1. Состояние квартиры и имущество", "2. Счётчики и ключи", "3. Подписи сторон"),
        "fields": [
            _field("handover_giver", "ФИО передающей стороны"),
            _field("handover_receiver", "ФИО принимающей стороны"),
            _field("handover_address", "Адрес квартиры"),
            _field("handover_agreement", "Номер (при наличии) и дата договора найма"),
            _field("handover_date", "Дата передачи", "date"),
            _field("handover_condition", "Состояние квартиры и замечания", "textarea", limit=1400),
            _field("handover_inventory", "Мебель, техника и другое имущество", required=False, blank_text="____________________"),
            _field("handover_meters", "Показания счётчиков и их номера", required=False, blank_text="____________________"),
            _field("handover_keys", "Количество комплектов ключей"),
        ],
    },
    "services-claim": {
        "idtf": "document_type_service_defect_claim",
        "title": "Претензия по недостаткам работы или услуги",
        "description": "Обращение к исполнителю при некачественном ремонте, уборке или другой работе либо услуге.",
        "filename": "pretenziya-po-usluge.docx",
        "source": ("Закон Республики Беларусь «О защите прав потребителей», ст. 31",
                   "https://etalonline.by/document/?regnum=H10200090"),
        "help": "Укажите, какой результат обещали, какие недостатки выявлены и что вы просите у исполнителя.",
        "fields": [
            _field("complaint_provider", "Наименование и адрес исполнителя"),
            _field("complaint_customer", "ФИО и адрес потребителя"),
            _field("complaint_contact", "Телефон или электронная почта"),
            _field("complaint_order_date", "Дата заказа", "date"),
            _field("complaint_service", "Работа или услуга и реквизиты заказа", "textarea", limit=1400),
            _field("complaint_defects", "Выявленные недостатки", "textarea", limit=1400),
            _field("complaint_demand", "Требование к исполнителю", "textarea", limit=1400),
            _field("complaint_evidence", "Приложения и доказательства", required=False, blank_text="____________________"),
            _field("complaint_date", "Дата претензии", "date"),
        ],
    },
    "quality-goods-return": {
        "idtf": "document_type_quality_goods_return",
        "title": "Заявление об обмене или возврате товара надлежащего качества",
        "description": "Заявление продавцу, если непродовольственный товар исправен, но, например, не подошёл размер.",
        "filename": "zayavlenie-ob-obmene-vozvrate-tovara.docx",
        "source": ("Закон Республики Беларусь «О защите прав потребителей», ст. 28",
                   "https://etalonline.by/document/?regnum=H10200090"),
        "help": "Проверьте срок и перечень товаров, которые нельзя вернуть или обменять по общему правилу. Укажите, пользовались ли товаром и в каком состоянии он сохранился.",
        "fields": [
            _field("return_seller", "Наименование и адрес продавца"),
            _field("return_customer", "ФИО и адрес потребителя"),
            _field("return_contact", "Телефон или электронная почта"),
            _field("return_item", "Наименование товара"),
            _field("return_purchase_date", "Дата передачи товара", "date"),
            _field("return_price", "Цена, BYN", format="money"),
            _field("return_condition", "Состояние товара и сведения об использовании"),
            _field("return_demand", "Причина и просьба об обмене или возврате", "textarea", limit=1400),
            _field("return_evidence", "Подтверждение покупки и приложения", required=False, blank_text="____________________"),
            _field("return_date", "Дата заявления", "date"),
        ],
    },
    "annual-leave": {
        "idtf": "document_type_annual_leave_request",
        "title": "Заявление о предоставлении трудового отпуска",
        "description": "Заявление нанимателю на ежегодный трудовой отпуск с указанием дат.",
        "filename": "zayavlenie-na-trudovoy-otpusk.docx",
        "source": ("Трудовой кодекс Республики Беларусь, ст. 168",
                   "https://etalonline.by/document/?regnum=HK9900296"),
        "help": "Сверьте даты с графиком отпусков или согласуйте их с нанимателем.",
        "date_order": ("leave_start", "leave_end",
                       "Окончание отпуска должно быть не раньше его начала."),
        "fields": [
            _field("leave_employer", "Наниматель или должностное лицо"),
            _field("leave_employee", "ФИО работника"),
            _field("leave_position", "Должность и подразделение"),
            _field("leave_start", "Начало отпуска", "date"),
            _field("leave_end", "Последний день отпуска", "date"),
            _field("leave_request_date", "Дата заявления", "date"),
        ],
    },
}


CATALOG_GROUPS = (
    ("purchases", "Покупки и услуги", ("sale-agreement", "services-agreement", "consumer-claim",
                                    "quality-goods-return", "services-claim")),
    ("property", "Жильё и имущество", ("apartment-rental", "apartment-handover", "equipment-rental")),
    ("employment", "Работа", ("annual-leave", "resignation", "employment-certificate")),
    ("appeals", "Обращения", ("citizen-appeal",)),
    ("loans", "Займы", ("loan-agreement", "loan-receipt")),
)


def values_for_document(doc, values):
    formatted = values.copy()
    for field in doc["fields"]:
        key = field["key"]
        value = values[key]
        if not value and "blank_text" in field:
            formatted[key] = field["blank_text"]
        elif field["type"] == "date" and value:
            year, month, day = value.split("-")
            formatted[key] = f"{day}.{month}.{year}"
    return formatted


def field_value(field, value):
    """Нормализует значение и возвращает ошибку формата, если она есть."""
    value = " ".join(value.split())
    if not value:
        return value, None
    if len(value) > field.get("limit", FIELD_LIMIT):
        return value, "Сократите значение."
    if any(not char.isprintable() for char in value):
        return value, "Удалите управляющие символы."
    if field["type"] == "select" and value not in dict(field["options"]):
        return value, "Выберите один из вариантов."
    if field["type"] == "date":
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            return value, "Укажите существующую дату в формате ГГГГ-ММ-ДД."
    if field.get("format") in ("money", "area"):
        is_area = field["format"] == "area"
        if not re.fullmatch(r"[0-9]{1,12}(?:[.,][0-9]{1,2})?", value):
            return value, ("Укажите площадь в м², до двух знаков после запятой."
                           if is_area else "Укажите сумму в BYN, до двух знаков после запятой.")
        amount = Decimal(value.replace(",", "."))
        if amount <= 0:
            return value, ("Укажите площадь больше нуля." if is_area else "Укажите сумму больше нуля.")
        value = f"{amount:.2f}".replace(".", ",")
    if field["key"] == "deadline_days" and not re.fullmatch(r"[1-9][0-9]{0,8}", value):
        return value, "Укажите положительное целое число дней."
    return value, None
