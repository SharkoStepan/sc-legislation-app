import json
import os
import re
import unittest
from html import unescape
from io import BytesIO
from unittest.mock import patch

import sc_client.client as sc_client
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from sc_kpm import ScServer

from service import create_app
from service.agents.documents import OstisDocumentAgent
from service.exceptions import AgentError
from service.utils.document_forms import DOCUMENT_FORMS
from service.utils.docx_export import build_docx


VALUES = {
    "seller_name": "Магазин «Пример»",
    "seller_address": "Минск, ул. Тестовая, 1",
    "consumer_name": "Иванов Иван",
    "consumer_address": "Минск, ул. Тестовая, 2",
    "goods_name": "телефон",
    "purchase_date": "2026-09-10",
    "purchase_price": "499.90",
    "defect_description": "Не включается\r\nпосле зарядки",
    "demand_type": "repair",
    "deadline_days": "14",
    "penalty_requested": "no",
}

EMPLOYEE = {
    "employer_name": "ООО «Пример»",
    "employee_name": "Иванов Иван",
    "employee_position": "Инженер",
    "document_date": "2026-12-04",
}

RENTAL_VALUES = {
    "rental_landlord_name": "Алексей Сергеевич Белый",
    "rental_landlord_document": "учебный паспорт НА 0000000, выдан условным органом 10.02.2020",
    "rental_landlord_id": "УЧЕБНЫЙ-001",
    "rental_tenant_name": "Мария Андреевна Садовая",
    "rental_tenant_document": "учебный паспорт НВ 0000000, выдан условным органом 20.03.2021",
    "rental_tenant_id": "УЧЕБНЫЙ-002",
    "rental_tenant_birth_date": "1998-06-15",
    "rental_place": "Минск",
    "rental_signing_date": "2026-12-10",
    "rental_handover_date": "2027-01-01",
    "rental_term": "с 01.01.2027 по 31.12.2027",
    "rental_address": "г. Минск, ул. Учебная, д. 10, кв. 8",
    "rental_area": "52.4",
    "rental_characteristics": (
        "5-й этаж 9-этажного панельного дома; две изолированные комнаты общей жилой "
        "площадью 31 м², кухня 9 м² с электроплитой, раздельный санузел, коридор, балкон. "
        "Центральное отопление, водоснабжение, канализация, электричество, лифт"
    ),
    "rental_title_details": "учебная выписка из регистра № 000-У от 09.12.2026",
    "rental_household": "Не указаны",
    "rental_existing_residents": "Нет",
    "rental_inventory": "Холодильник, стиральная машина, два комплекта ключей",
    "rental_services": "Не предусмотрены",
    "rental_amount": "950",
    "rental_payment_terms": (
        "ежемесячно не позднее 5-го числа оплачиваемого месяца переводом наймодателю"
    ),
    "rental_utility_terms": "ЖКУ оплачивает наниматель по платёжным документам",
    "rental_extra_terms": "Состояние квартиры и передаваемого имущества фиксируется в акте приёма-передачи",
}

NEW_DOCUMENTS = (
    ("resignation",
     {**EMPLOYEE, "last_working_day": "2027-01-11"},
     "last_working_day", "последним рабочим днём", "11.01.2027"),
    ("employment-certificate",
     {**EMPLOYEE, "salary_period": "январь — ноябрь 2026 года"},
     "employer_name", "статьёй 51", "январь — ноябрь 2026 года"),
    ("loan-receipt",
     {
         "borrower_name": "Иванов Иван", "borrower_address": "Минск, ул. Тестовая, 1",
         "lender_name": "Петров Пётр", "lender_address": "Минск, ул. Тестовая, 2",
         "loan_amount": "400.5", "loan_place": "Минск",
         "loan_received_date": "2026-12-01", "loan_due_date": "2027-01-20",
     },
     "loan_amount", "400,50 BYN", "беспроцентного займа"),
    ("citizen-appeal",
     {
         "appeal_recipient": "Городской исполнительный комитет",
         "appeal_sender": "Иванов Иван", "appeal_address": "Минск, ул. Тестовая, 1",
         "appeal_details": "Освещение во дворе отсутствует.",
         "appeal_request": "Проверить состояние фонарей.",
         "appeal_previous": "Ответ от 10 ноября 2026 г.",
         "appeal_attachments": "Фотография двора", "document_date": "2026-12-04",
     },
     "appeal_sender", "Освещение во дворе отсутствует", "Фотография двора"),
    ("loan-agreement",
     {
         "borrower_name": "Иванов Иван", "borrower_address": "Минск, ул. Тестовая, 1",
         "lender_name": "Петров Пётр", "lender_address": "Минск, ул. Тестовая, 2",
         "loan_amount": "500", "loan_place": "Минск",
         "loan_agreement_date": "2026-12-11", "loan_due_date": "2027-01-20",
     },
     "loan_amount", "500,00 BYN", "Подпись заимодавца"),
)


class DocumentPageTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("config.TestingConfig")
        self.app.config["DOCUMENT_OLLAMA_MODEL"] = ""
        self.browser = self.app.test_client()
        with self.browser.session_transaction() as session:
            session["guest_mode"] = True

    def test_invalid_form_stays_on_page(self):
        with patch("service.views.check_document") as check:
            response = self.browser.post("/documents", data={
                **VALUES, "purchase_date": "2026-02-30", "purchase_price": "-1",
                "deadline_days": "0", "demand_type": "bad",
            })
        self.assertIn("существующую дату", response.text)
        self.assertIn("Укажите сумму", response.text)
        self.assertIn("положительное целое", response.text)
        self.assertIn("Выберите один из вариантов", response.text)
        self.assertIn("Иванов Иван", response.text)
        check.assert_not_called()

    def test_catalog_lists_working_document_forms(self):
        response = self.browser.get("/templates/catalog")
        for slug, doc in DOCUMENT_FORMS.items():
            with self.subTest(slug=slug):
                self.assertIn(f'href="/documents/{slug}"', response.text)
                self.assertIn(doc["title"], response.text)
                page = self.browser.get(f"/documents/{slug}")
                self.assertEqual(page.status_code, 200)
                self.assertIn(f'name="{doc["fields"][0]["key"]}"', page.text)
        self.assertEqual(self.browser.get("/documents/unknown").status_code, 404)

    def test_loan_cannot_be_due_before_receipt(self):
        loan = NEW_DOCUMENTS[2][1]
        with patch("service.views.check_document") as check:
            response = self.browser.post("/documents/loan-receipt", data={
                **loan, "loan_due_date": "2026-11-30",
            })
        self.assertIn("Дата возврата должна быть не раньше даты получения денег", response.text)
        check.assert_not_called()

    def test_rental_validates_dates_and_area_before_ostis(self):
        with patch("service.views.check_document") as check:
            response = self.browser.post("/documents/apartment-rental", data={
                **RENTAL_VALUES, "rental_area": "0", "rental_handover_date": "2026-01-01",
            })
        self.assertIn("Укажите площадь больше нуля", response.text)
        self.assertIn("Дата передачи квартиры должна быть не раньше даты подписания", response.text)
        check.assert_not_called()

    @unittest.skipUnless(os.environ.get("TEST_OSTIS_URL"), "requires a running sc-machine")
    def test_rental_contract_uses_ostis_and_downloads_docx(self):
        with ScServer(os.environ["TEST_OSTIS_URL"]).connect():
            path = "/documents/apartment-rental"
            incomplete = self.browser.post(path, data={**RENTAL_VALUES, "rental_tenant_name": ""})
            self.assertIn("Не заполнены обязательные поля", incomplete.text)
            self.assertNotIn("Предварительный просмотр", incomplete.text)

            preview = self.browser.post(path, data=RENTAL_VALUES)
            self.assertIn("Предварительный просмотр", preview.text)
            self.assertIn("950,00 BYN", preview.text)
            self.assertIn("52,40 м²", preview.text)

            response = self.browser.post(path, data={
                **RENTAL_VALUES, "rental_inventory": "", "action": "download",
            })
            self.assertEqual(response.status_code, 200)
            self.assertIn("dogovor-naima-kvartiry.docx", response.headers["Content-Disposition"])
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            docx = Document(BytesIO(response.data))
            self.assertEqual(docx.paragraphs[0].text, "ДОГОВОР")
            headings = [p.text for p in docx.paragraphs if p.style.name == "Heading 2"]
            self.assertEqual(headings, list(DOCUMENT_FORMS["apartment-rental"]["section_headings"]))
            body = "\n".join(p.text for p in docx.paragraphs)
            self.assertIn("в день его регистрации", body)
            self.assertIn("Подпись наймодателя", body)
            self.assertIn("Подпись нанимателя", body)
            self.assertIn("Дата регистрации: ____________________", body)
            self.assertIn("Передаваемое имущество: ____________________.", body)
            self.assertNotRegex(body, r"%[a-z_]+%")

    def test_existing_claim_uses_a4_and_separates_heading_and_signature(self):
        old_text = (
            "Продавцу: Магазин, Минск. От потребителя: Иванов Иван, Минск. ПРЕТЕНЗИЯ"
            "\n\nПрошу заменить товар."
        )
        docx = Document(build_docx(old_text))
        page = docx.sections[0]
        self.assertAlmostEqual(page.page_width.mm, 210, places=1)
        self.assertAlmostEqual(page.page_height.mm, 297, places=1)
        heading = docx.paragraphs[1]
        self.assertEqual(heading.text, "ПРЕТЕНЗИЯ")
        self.assertEqual(heading.style.paragraph_format.alignment, WD_ALIGN_PARAGRAPH.CENTER)
        self.assertTrue(heading.style.font.bold)
        self.assertGreater(heading.style.font.size.pt, docx.styles["Normal"].font.size.pt)
        self.assertEqual(heading.style.font.name, "Times New Roman")
        self.assertIn("Подпись", docx.paragraphs[-1].text)

    @unittest.skipUnless(os.environ.get("TEST_OSTIS_URL"), "requires a running sc-machine")
    def test_everyday_documents_preview_and_download(self):
        examples = {
            "sale-agreement": "ДОГОВОР КУПЛИ-ПРОДАЖИ",
            "services-agreement": "ДОГОВОР ВОЗМЕЗДНОГО ОКАЗАНИЯ УСЛУГ",
            "equipment-rental": "ДОГОВОР АРЕНДЫ",
            "apartment-handover": "АКТ ПРИЁМА-ПЕРЕДАЧИ КВАРТИРЫ",
            "services-claim": "ПРЕТЕНЗИЯ",
            "quality-goods-return": "ЗАЯВЛЕНИЕ",
            "annual-leave": "ЗАЯВЛЕНИЕ",
        }
        with ScServer(os.environ["TEST_OSTIS_URL"]).connect():
            for slug, title in examples.items():
                with self.subTest(slug=slug):
                    doc = DOCUMENT_FORMS[slug]
                    route = f"/documents/{slug}"
                    date = "2027-01-15"
                    entry = "Учебное значение"
                    values = {
                        field["key"]: (
                            "" if not field["required"] else
                            date if field["type"] == "date" else
                            "125.5" if field.get("format") == "money" else entry
                        )
                        for field in doc["fields"]
                    }
                    required = doc["fields"][0]["key"]
                    incomplete = self.browser.post(route, data={**values, required: ""})
                    self.assertIn("Не заполнены обязательные поля", incomplete.text)
                    preview = self.browser.post(route, data=values)
                    self.assertIn("Предварительный просмотр", preview.text)
                    self.assertIn(entry, preview.text)

                    result = self.browser.post(route, data={**values, "action": "download"})
                    self.assertIn(doc["filename"], result.headers.get("Content-Disposition", ""))
                    paragraphs = Document(BytesIO(result.data)).paragraphs
                    self.assertIn(title, [p.text for p in paragraphs if p.style.name == "Title"])
                    self.assertEqual([p.text for p in paragraphs if p.style.name == "Heading 2"],
                                     list(doc.get("section_headings", ())))
                    body = "\n".join(p.text for p in paragraphs)
                    self.assertIn("Подпись", paragraphs[-1].text)
                    self.assertIn(entry, body)
                    self.assertIn("15.01.2027", body)
                    self.assertNotRegex(body, r"%[a-z_]+%")

    @unittest.skipUnless(os.environ.get("TEST_OSTIS_URL"), "requires a running sc-machine")
    def test_new_document_forms_use_ostis_and_download_docx(self):
        with ScServer(os.environ["TEST_OSTIS_URL"]).connect():
            for slug, values, missing_field, expected, detail in NEW_DOCUMENTS:
                with self.subTest(slug=slug):
                    route = f"/documents/{slug}"
                    incomplete = self.browser.post(route, data={**values, missing_field: ""})
                    self.assertIn("Не заполнены обязательные поля", incomplete.text)
                    self.assertNotIn("Предварительный просмотр", incomplete.text)

                    preview = self.browser.post(route, data=values)
                    self.assertIn("Предварительный просмотр", preview.text)
                    self.assertIn(expected, preview.text)

                    result = self.browser.post(route, data={**values, "action": "download"})
                    self.assertIn(DOCUMENT_FORMS[slug]["filename"], result.headers["Content-Disposition"])
                    docx = Document(BytesIO(result.data))
                    paragraphs = [p.text for p in docx.paragraphs]
                    headings = [p for p in docx.paragraphs if p.style.name == "Title"]
                    self.assertEqual(len(headings), 1)
                    self.assertEqual(headings[0].style.paragraph_format.alignment, WD_ALIGN_PARAGRAPH.CENTER)
                    text = "\n".join(paragraphs)
                    self.assertIn(expected, text)
                    self.assertIn(detail, text)
                    self.assertIn("Подпись", paragraphs[-1])
                    self.assertNotRegex(text, r"%[a-z_]+%")

            appeal = NEW_DOCUMENTS[3][1]
            result = self.browser.post("/documents/citizen-appeal", data={
                **appeal, "action": "download", "appeal_previous": "", "appeal_attachments": "",
            })
            text = "\n".join(p.text for p in Document(BytesIO(result.data)).paragraphs)
            self.assertNotIn("Результаты предыдущего рассмотрения", text)
            self.assertNotIn("Приложения:", text)

    def test_unavailable_machine_preserves_form(self):
        with patch("service.agents.documents.is_connected", return_value=False):
            response = self.browser.post("/documents", data=VALUES)
        self.assertIn("Ошибка при обращении к системе", response.text)
        self.assertIn("Иванов Иван", response.text)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_extraction_requires_separate_confirmation(self):
        self.app.config["DOCUMENT_OLLAMA_MODEL"] = "test-model"
        data = {
            "goods_name": {"value": "телефон", "quote": "Купил телефон"},
            "seller_name": {"value": "неизвестный магазин", "quote": "Купил телефон"},
            "demand_type": {"value": "refund", "quote": "Хочу вернуть деньги"},
            "purchase_date": {"value": "2026-02-30", "quote": "Купил телефон"},
        }
        with (
            patch("service.utils.document_extraction._request", side_effect=[
                {"response": "malformed"}, {"response": json.dumps(data)},
            ]) as model,
            patch("service.views.generate_document") as generate,
        ):
            response = self.browser.post("/documents", data={
                "action": "extract",
                "description": "Купил телефон. Хочу вернуть деньги.",
            })
        self.assertIn('value="телефон"', response.text)
        self.assertNotIn("неизвестный магазин", response.text)
        self.assertIn('value="refund" selected', response.text)
        self.assertIn("Проверьте заполненные поля", response.text)
        self.assertNotIn("Предварительный просмотр", response.text)
        self.assertEqual(model.call_count, 2)
        generate.assert_not_called()

    def test_unavailable_model_keeps_manual_input(self):
        self.app.config["DOCUMENT_OLLAMA_MODEL"] = "test-model"
        with patch("service.utils.document_extraction._request", side_effect=ConnectionRefusedError):
            response = self.browser.post("/documents", data={
                "action": "extract", "description": "Купил телефон", "goods_name": "телефон",
            })
        self.assertIn("Локальная модель недоступна", response.text)
        self.assertIn('value="телефон"', response.text)

    @unittest.skipUnless(os.environ.get("TEST_OSTIS_URL"), "requires a running sc-machine")
    def test_preview_docx_and_missing_fields_with_real_agents(self):
        with ScServer(os.environ["TEST_OSTIS_URL"]).connect():
            missing = self.browser.post("/documents", data={**VALUES, "goods_name": "  "})
            self.assertIn("Не заполнены обязательные поля", missing.text)
            self.assertNotIn("Предварительный просмотр", missing.text)

            preview = self.browser.post("/documents", data=VALUES)
            self.assertIn("Предварительный просмотр", preview.text)
            self.assertIn("499,90 BYN", preview.text)
            self.assertIn("Не включается после зарядки", preview.text)
            self.assertIn("безвозмездно устранить недостаток", preview.text)
            self.assertNotIn("Прошу также выплатить неустойку", preview.text)

            values = {
                **VALUES, "action": "download", "demand_type": "refund",
                "penalty_requested": "yes", "defect_description": "Маркировка %seller_name%",
                "claim_attachments": "Копия чека",
            }
            html = self.browser.post("/documents", data={**values, "action": "preview"}).text
            generated_text = unescape(re.search(r'<pre class="doc-preview">(.*?)</pre>', html, re.S)[1])
            response = self.browser.post("/documents", data=values)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.headers["Content-Disposition"].startswith("attachment;"))
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            docx = Document(BytesIO(response.data))
            paragraphs = [p.text for p in docx.paragraphs]
            text = "\n".join(paragraphs)
            self.assertEqual(docx.paragraphs[1].style.name, "Title")
            self.assertEqual(paragraphs[1], "ПРЕТЕНЗИЯ")
            self.assertIn("10.09.2026", text)
            self.assertIn("Маркировка %seller_name%", text)
            self.assertIn("вернуть уплаченную сумму 499,90 BYN", text)
            self.assertIn("выплатить неустойку", text)
            self.assertIn("Приложения: Копия чека", text)
            self.assertIn("Подпись", paragraphs[-1])
            result, submitted = sc_client.search_links_by_contents(
                generated_text,
                "seller_name=Магазин «Пример»\nseller_address=Минск, ул. Тестовая, 1\n"
                "consumer_name=Иванов Иван\nconsumer_address=Минск, ул. Тестовая, 2\n"
                "goods_name=телефон\npurchase_date=10.09.2026\npurchase_price=499,90\n"
                "defect_description=Маркировка %seller_name%\ndemand_type=refund\n"
                "deadline_days=14\npenalty_requested=yes\nclaim_attachments=Копия чека"
            )
            self.assertFalse(result)
            self.assertFalse(submitted)
            with self.assertRaises(AgentError):
                OstisDocumentAgent().generate("document_type_not_configured", VALUES)
