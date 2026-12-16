import os
import unittest
import wave
from io import BytesIO
from unittest.mock import patch

from service import create_app
from service.utils.document_forms import CATALOG_GROUPS, DOCUMENT_FORMS
from service.utils.document_recommendation import RULES, recommend_document
from service.utils.document_semantics import rank_intents
from service.utils.document_speech import MAX_VOICE_BYTES, VOICE_RATE, VoiceUnavailable, transcribe_voice


class DocumentRecommendationTests(unittest.TestCase):
    def test_examples_per_document(self):
        examples = {
            "apartment-rental": (
                "Хочу снять квартиру в Минске на год.",
                "Сдаю свою квартиру знакомому, хочу согласовать оплату.",
            ),
            "consumer-claim": (
                "Купила наушники в магазине, они сломались через неделю.",
                "Новый телефон не включается, хочу вернуть деньги.",
            ),
            "resignation": (
                "У меня бессрочный трудовой договор. Хочу уволиться.",
                "Хочу уйти с работы по собственному желанию.",
            ),
            "employment-certificate": (
                "Для банка нужна справка с места работы.",
                "Хочу запросить у нанимателя справку о зарплате.",
            ),
            "loan-receipt": (
                "Деньги уже переданы. Как подтвердить, что это заём?",
                "Я дал соседу в долг двести рублей, хочу расписку.",
            ),
            "citizen-appeal": (
                "Хочу пожаловаться в исполком: во дворе давно нет света.",
                "Как написать обращение в администрацию района?",
            ),
            "loan-agreement": (
                "Хочу одолжить знакомому деньги и записать условия возврата.",
                "Собираюсь дать ему двести рублей в долг.",
                "друг просит денег в долг",
                "Подруга попросила у меня денег взаймы.",
                "Приятель хочет занять пятьсот рублей до зарплаты.",
            ),
            "sale-agreement": (
                "Хочу продать велосипед знакомому.",
                "Нужен договор купли-продажи стиральной машины.",
            ),
            "services-agreement": (
                "Хочу заказать услуги переводчика на месяц.",
                "Хочу нанять репетитора и договориться об оплате.",
            ),
            "apartment-handover": (
                "Переезжаю в съёмную квартиру, хочу зафиксировать состояние и ключи.",
                "При возврате квартиры хочу записать показания счётчиков.",
            ),
            "quality-goods-return": (
                "Обувь не подошла по размеру, хочу вернуть.",
                "Новый телефон исправен, хочу вернуть товар надлежащего качества.",
            ),
            "services-claim": (
                "Мне плохо отремонтировали телефон.",
                "В сервисе некачественно починили ноутбук.",
            ),
            "equipment-rental": (
                "Хочу арендовать перфоратор на выходные.",
                "Нужно взять в аренду проектор на один день.",
            ),
            "annual-leave": (
                "Надо написать заявление на отпуск с понедельника.",
                "Хочу уйти в ежегодный оплачиваемый отпуск.",
            ),
        }
        self.assertEqual(set(examples), {rule.key for rule in RULES})
        for key, descriptions in examples.items():
            for description in descriptions:
                with self.subTest(description=description):
                    result = recommend_document(description)
                    self.assertEqual([document.key for document in result.documents], [key])
        self.assertEqual({rule.template for rule in RULES if rule.template}, set(DOCUMENT_FORMS))
        grouped = [slug for _, _, slugs in CATALOG_GROUPS for slug in slugs]
        self.assertCountEqual(grouped, DOCUMENT_FORMS.keys())

    def test_unclear_and_out_of_scope_situations(self):
        for description in (
            "Нужна помощь с документом.",
            "Работаю по срочному договору и хочу уволиться.",
            "Не хочу увольняться, меня увольняют.",
            "Сосед не возвращает деньги, которые я одолжил.",
            "Хочу расторгнуть договор найма квартиры.",
            "Хочу продать автомобиль и оформить сделку.",
            "Хочу купить квартиру. Какой договор нужен?",
            "Хочу взять отпуск за свой счёт.",
        ):
            with self.subTest(description=description):
                result = recommend_document(description)
                self.assertFalse(result.documents)
                self.assertTrue(result.clarification)

    def test_multiple_intents_and_priority(self):
        description = "Нужна справка с места работы. Также хочу снять квартиру."
        result = recommend_document(description)
        self.assertEqual([doc.key for doc in result.documents],
                         ["employment-certificate", "apartment-rental"])

    def test_loan_followups_keep_the_stage(self):
        result = recommend_document("Деньги в долг.")
        self.assertIn("Деньги уже передали", result.clarification)
        planned = recommend_document("ещё не дал", result.topic)
        self.assertEqual(planned.documents[0].template, "loan-agreement")
        cash = recommend_document("уже передал наличными", planned.topic)
        self.assertEqual(cash.documents[0].template, "loan-receipt")
        transfer = recommend_document("уже перевёл", planned.topic)
        self.assertFalse(transfer.documents)
        self.assertIn("подтверждение перевода", transfer.clarification)
        dispute = recommend_document("Срок возврата уже вышел.", cash.topic)
        self.assertEqual(dispute.topic, "loan-dispute")
        self.assertFalse(recommend_document("есть расписка", dispute.topic).documents)
        self.assertFalse(recommend_document("Нужна расписка за ключи.").documents)

    def test_purchase_followup_distinguishes_condition(self):
        question = recommend_document("Как вернуть покупку?")
        self.assertIn("не подошёл", question.clarification)
        fault = recommend_document("Там трещина", question.topic)
        self.assertEqual(fault.documents[0].template, "consumer-claim")
        intact = recommend_document("Не сломался, просто размер не тот", question.topic)
        self.assertEqual(intact.documents[0].template, "quality-goods-return")

    def test_open_ended_and_out_of_catalog_questions(self):
        examples = (
            ("Привет!", "помогу подобрать"),
            ("Что сегодня приготовить на ужин?", "помогу подобрать"),
            ("Как подать на развод, какой документ брать?", "семейным вопросам"),
            ("Потерял паспорт, что делать?", "нет формы"),
            ("Хочу взять отпуск за свой счёт.", "нет готовой формы"),
            ("Продаю легковую машину соседу.", "отдельная форма"),
        )
        for description, message in examples:
            with self.subTest(description=description):
                result = recommend_document(description)
                self.assertFalse(result.documents)
                self.assertIn(message, result.clarification)

    def test_semantic_fallback_and_ambiguous_result(self):
        phrase = "Как бы написать шефу чтоб отпустил на море на две недели"
        with patch("service.utils.document_recommendation.rank_intents",
                   return_value=[("annual-leave", 0.79), ("resignation", 0.53)]):
            self.assertEqual(recommend_document(phrase).documents[0].template, "annual-leave")
        with patch("service.utils.document_recommendation.rank_intents",
                   return_value=[("consumer-claim", 0.69), ("quality-goods-return", 0.67)]):
            result = recommend_document("Что можно сделать с недавним приобретением?")
            self.assertFalse(result.documents)
            self.assertTrue(result.replies)

    @unittest.skipUnless(os.environ.get("TEST_DOCUMENT_INTENTS"), "requires a local intent model")
    def test_local_model_understands_conversational_phrasing(self):
        cases = {
            "Как бы написать шефу чтоб отпустил на море на две недели": "annual-leave",
            "Мы собираемся временно переехать в чужой дом, платим хозяйке": "apartment-rental",
            "мне надо написать что я ухожу от работодателя": "resignation",
        }
        for description, template in cases.items():
            with self.subTest(description=description):
                with patch("service.utils.document_recommendation.rank_intents", wraps=rank_intents) as semantic:
                    result = recommend_document(description)
                semantic.assert_called_once_with(description)
                self.assertEqual([document.template for document in result.documents], [template])


class DocumentSpeechTests(unittest.TestCase):
    @staticmethod
    def _recording(level):
        buffer = BytesIO()
        with wave.open(buffer, "wb") as file:
            file.setparams((1, 2, VOICE_RATE, 0, "NONE", "not compressed"))
            file.writeframes(level.to_bytes(2, byteorder="little", signed=True) * VOICE_RATE)
        return buffer.getvalue()

    def test_digital_silence_returns_no_text(self):
        with patch("service.utils.document_speech._transcribe_whisper") as whisper:
            self.assertEqual(transcribe_voice(self._recording(0)), "")
        whisper.assert_not_called()

    def test_prefers_local_whisper_with_vosk_as_fallback(self):
        with (
            patch("service.utils.document_speech._whisper_available", return_value=True),
            patch("service.utils.document_speech._vosk_available", return_value=True),
            patch("service.utils.document_speech._transcribe_whisper", return_value="Хочу снять квартиру.") as whisper,
            patch("service.utils.document_speech._transcribe_vosk", return_value="хочу снять квартиру") as vosk,
        ):
            self.assertEqual(transcribe_voice(self._recording(1500)), "Хочу снять квартиру.")
            vosk.assert_not_called()
            whisper.side_effect = RuntimeError("model unavailable")
            self.assertEqual(transcribe_voice(self._recording(1500)), "хочу снять квартиру")
            vosk.assert_called_once()


class DocumentRecommendationRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app("config.TestingConfig").test_client()
        with self.client.session_transaction() as session:
            session["guest_mode"] = True

    def test_catalog_through_recommendation_to_form(self):
        response = self.client.get("/templates")
        self.assertIn("Чат по подбору документа", response.text)
        self.assertIn(b'href="/templates/catalog"', response.data)
        response = self.client.post("/templates", data={
            "description": "Сдаю квартиру на год.",
        })
        self.assertIn("Договор найма квартиры", response.get_data(as_text=True))
        self.assertIn(b'href="/documents/apartment-rental"', response.data)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/documents/apartment-rental").status_code, 200)

    def test_clarification_and_reference_only(self):
        response = self.client.post("/templates", data={
            "description": "Есть вопрос.",
        })
        self.assertIn("Уточните, что произошло", response.get_data(as_text=True))
        response = self.client.post("/templates", data={
            "description": "Хочу купить квартиру.",
        })
        self.assertIn("договора купли-продажи", response.get_data(as_text=True))
        self.assertNotIn(b'href="/documents/', response.data)

    def test_chat_accepts_followup_and_links_loan_agreement(self):
        headers = {"Accept": "application/json"}
        response = self.client.post("/templates", data={
            "description": "друг просит денег в долг",
        }, headers=headers)
        self.assertIn('href="/documents/loan-agreement"', response.json["answer"])
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        response = self.client.post("/templates", data={
            "description": "уже передал наличными", "topic": response.json["topic"],
        }, headers=headers)
        self.assertIn('href="/documents/loan-receipt"', response.json["answer"])

    def test_input_validation_and_escaping(self):
        response = self.client.post("/templates/recommend", data={"description": " "})
        self.assertIn("Допустимо до", response.get_data(as_text=True))
        response = self.client.post("/templates/recommend", data={
            "description": "<script>alert(1)</script>",
        })
        self.assertIn(b"&lt;script&gt;", response.data)
        self.assertNotIn(b"<script>alert(1)", response.data)

    def test_transcription_body_and_size(self):
        endpoint = "/templates/recommend/transcribe"
        self.assertEqual(self.client.post(endpoint, data="abc").status_code, 415)
        response = self.client.post(endpoint, data=b"bad", content_type="audio/wav")
        self.assertEqual(response.status_code, 400)
        response = self.client.post(endpoint, data=b"0" * (MAX_VOICE_BYTES + 1), content_type="audio/wav")
        self.assertEqual(response.status_code, 413)

    def test_transcription_outcomes(self):
        audio = BytesIO()
        with wave.open(audio, "wb") as file:
            file.setparams((1, 2, VOICE_RATE, 0, "NONE", "not compressed"))
            file.writeframes(b"\0\0" * VOICE_RATE)
        endpoint = "/templates/recommend/transcribe"

        with patch("service.views.transcribe_voice", return_value="Хочу снять квартиру"):
            response = self.client.post(endpoint, data=audio.getvalue(), content_type="audio/wav")
        self.assertEqual(response.json["text"], "Хочу снять квартиру")
        self.assertEqual(response.headers["Cache-Control"], "no-store")

        with patch("service.views.transcribe_voice", return_value=""):
            response = self.client.post(endpoint, data=audio.getvalue(), content_type="audio/wav")
        self.assertEqual(response.status_code, 422)

        with patch("service.views.transcribe_voice", side_effect=VoiceUnavailable("Введите текст.")):
            response = self.client.post(endpoint, data=audio.getvalue(), content_type="audio/wav")
        self.assertEqual(response.status_code, 503)
