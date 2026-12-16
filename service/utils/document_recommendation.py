"""Подбор документа по словам и сочетаниям в описании ситуации."""

import re
from dataclasses import dataclass
from typing import Optional, Tuple

from .document_semantics import rank_intents


@dataclass(frozen=True)
class DocumentRule:
    key: str
    title: str
    reason: str
    named: str
    topic: str
    intent: str
    excluded: str = ""
    template: Optional[str] = None


RULES = (
    DocumentRule(
        "apartment-rental", "Договор найма квартиры",
        "Можно зафиксировать, кто будет жить в квартире, на какой срок и за какую плату.",
        r"договор\w* (?:найма|аренды) (?:квартир\w*|жил\w*|жиль\w*)",
        r"квартир\w*|комнат\w*|жиль\w*|жильц\w*|квартиросъемщик\w*",
        r"снят\w*|сда(?:ть|ю|ем|вать|ется)|сдад\w*|арендова\w*|сним\w*|нанят\w*|"
        r"съем\w*|арендатор\w*|пустить|засел\w*|оформить (?:проживан\w*|найм|аренду)",
        r"высел\w*|не возвращ\w* залог\w*|задолж\w* по аренде|"
        r"не хочу (?:снимать|снять|сдавать|сдать)|расторг\w* договор\w* (?:найма|аренды)",
        "apartment-rental",
    ),
    DocumentRule(
        "consumer-claim", "Претензия потребителя о недостатках товара",
        "В претензии к продавцу можно описать недостаток товара и сформулировать своё требование.",
        r"претензи\w* (?:потребител\w*|продавц\w*|магазин\w*|о недостатк\w* товара)",
        r"товар\w*|магазин\w*|продав\w*|купил\w*|покупк\w*|"
        r"телефон\w*|ноутбук\w*|холодильник\w*|техник\w*|обув\w*|наушник\w*|"
        r"чайник\w*|кофевар\w*|куртк\w*|пылесос\w*|зарядк\w*",
        r"брак\w*|дефект\w*|недостат\w*|сломал\w*|развали\w*|бракован\w*|"
        r"не включа\w*|не работает|не заряжа\w*|потек\w*|течет|неисправ\w*|некачествен\w*|гарантийн\w*",
        r"товар\w* надлежащего качества|недостатков нет|товар исправен|нет брака|"
        r"не сломал\w*|без дефект\w*",
        "consumer-claim",
    ),
    DocumentRule(
        "resignation", "Заявление об увольнении по желанию работника",
        "Шаблон подходит для подачи заявления по желанию работника при бессрочном трудовом договоре.",
        r"заявлени\w* (?:об увольнени\w*|на увольнени\w*)|уволиться по собственному желанию",
        r"работ\w*|работодател\w*|нанимател\w*|должност\w*|"
        r"собственн\w* желани\w*|бессрочн\w*|трудов\w* договор\w*|хочу|планирую",
        r"уволиться|расторгнуть бессрочн\w* трудов\w* договор\w*|уйти с работы|"
        r"увольняюсь|увольнен\w* по своему желанию",
        r"срочн\w* (?:трудов\w* )?договор\w*|по соглашению сторон|"
        r"меня увольняют|уволили|не хочу увольняться|не хочу уволиться|"
        r"(?:работаю|устроен\w*) по контракту",
        "resignation",
    ),
    DocumentRule(
        "employment-certificate", "Заявление о выдаче справки о работе и заработной плате",
        "Можно письменно запросить у нанимателя сведения о работе и заработной плате.",
        r"справк\w* (?:с места работы|о работе|о зарплат\w*|о доход\w*|о заработной плате)",
        r"работ\w*|зарплат\w*|заработ\w*|доход\w*|работодател\w*|нанимател\w*",
        r"справк\w*|подтверди\w* (?:место работы|доход\w*|заработ\w*)|бумаг\w* с работы в банк",
        template="employment-certificate",
    ),
    DocumentRule(
        "loan-receipt", "Расписка о получении денег в долг",
        "Расписка поможет подтвердить передачу денег и зафиксировать срок их возврата.",
        "", "", "", template="loan-receipt",
    ),
    DocumentRule(
        "citizen-appeal", "Письменное обращение гражданина",
        "Так можно описать проблему, обратиться к органу или организации и запросить ответ.",
        r"письменн\w* обращени\w* (?:граждан\w*|в (?:исполком\w*|администраци\w*|госорган\w*))",
        r"исполком\w*|администраци\w*|госорган\w*|государственн\w* орган\w*|"
        r"городск\w* власт\w*|жэс\w*|жрэо\w*|районн\w* власт\w*|службу жкх|местн\w* управ\w*",
        r"жалоб\w*|жаловать\w*|пожаловаться|обратиться|обращени\w*|"
        r"сообщить|запрос\w*|попросить|написать|отправить|заявлени\w*",
        r"обжалова\w* (?:судебн\w*|решени\w* суда)|апелляци\w*",
        "citizen-appeal",
    ),
    DocumentRule(
        "loan-agreement", "Договор займа",
        "Можно согласовать сумму займа, срок и порядок возврата. "
        "В каталоге есть форма для беспроцентного займа в белорусских рублях между физическими лицами.",
        "", "", "", template="loan-agreement",
    ),
    DocumentRule(
        "sale-agreement", "Договор купли-продажи вещи",
        "Укажите, что передаёт продавец, в каком состоянии, по какой цене и на каких условиях.",
        r"договор\w* купли продажи",
        r"телефон\w*|вещ\w*|имуществ\w*|велик\w*|велосипед\w*|"
        r"ноутбук\w*|мебел\w*|диван\w*|шкаф\w*|комод\w*|коляск\w*|техник\w*|гитар\w*|стул\w*",
        r"продать|продам|покупаю|продаю|купить|куплю|оформить продаж\w*|оформить покупк\w*|"
        r"за деньг\w*|платит (?:\w+ ){0,4}рубл\w*",
        r"не хочу (?:продавать|продать|покупать|купить)|не возвращ\w*|сломал\w*|брак\w*|"
        r"расторг\w* договор\w* купли продажи|квартир\w*|недвижим\w*|"
        r"автомобил\w*|участ\w*|гараж\w*",
        "sale-agreement",
    ),
    DocumentRule(
        "services-agreement", "Договор возмездного оказания услуг",
        "Для будущего соглашения с исполнителем стоит описать услуги, оплату и сроки.",
        r"договор\w* (?:возмездн\w* )?оказания услуг",
        r"услуг\w*|консультаци\w*|репетитор\w*|уборк\w*|переводчик\w*|консультант\w*|урок\w*|заняти\w*",
        r"нанять|оказывать|договориться|заказать|согласовать|оформить|платн\w*|заключ\w* договор\w*",
        r"не выполни\w*|не оказал\w*|некачествен\w*|не возвращ\w*|расторг\w*",
        "services-agreement",
    ),
    DocumentRule(
        "apartment-handover", "Акт приёма-передачи квартиры",
        "В акте можно записать состояние квартиры, список имущества, показания счётчиков и количество ключей.",
        r"акт\w* (?:приема передачи|передачи|приемки) (?:квартир\w*|жил\w*|жиль\w*)",
        r"квартир\w*|жиль\w*|арендатор\w*|нанимател\w*",
        r"переда\w* ключ\w*|счетчик\w*|опись имущества|состояни\w*|приемк\w*|"
        r"осмотр\w*|принима\w* квартир\w*|возвращ\w* ключ\w*",
        template="apartment-handover",
    ),
    DocumentRule(
        "quality-goods-return", "Заявление об обмене или возврате товара надлежащего качества",
        "Укажите, почему хотите обменять или вернуть исправную покупку, и приложите подтверждение покупки.",
        r"(?:обмен\w*|возврат\w*|вернуть) (?:непродовольственн\w* )?товар\w* надлежащего качества|"
        r"не подош(?:ел|ла|ли) размер",
        r"товар\w*|одежд\w*|обув\w*|куртк\w*|плать\w*|джинс\w*|ботин\w*|"
        r"кроссовк\w*|магазин\w*|покупк\w*|телефон\w*",
        r"не подош\w*|не подход\w*|передума\w*|размер не тот|"
        r"оказал\w* (?:велики|велик|велика|малы|мал|мала)|жмут|"
        r"(?:вернуть|обменять) (?:\w+ ){0,3}(?:исправн\w*|надлежащего качества)",
        r"брак\w*|дефект\w*|неисправ\w*|сломал\w*|не включа\w*|не работает",
        "quality-goods-return",
    ),
    DocumentRule(
        "services-claim", "Претензия по недостаткам работы или услуги",
        "Опишите, какой результат обещал исполнитель, что получилось и что вы просите сделать.",
        r"претензи\w* (?:исполнител\w*|по услуг\w*|по ремонт\w*|по недостаткам (?:работ\w*|услуг\w*))",
        r"услуг\w*|исполнител\w*|сервис\w*|мастер\w*|ремонт\w*|починил\w*|"
        r"отремонтир\w*|уборк\w*|химчист\w*|подрядчик\w*",
        r"плохо|некачествен\w*|испорти\w*|не сделали|не выполни\w*|"
        r"не оказал\w*|не исправил\w*|переделать|опять сломал\w*|не работает|"
        r"снова барахлит|глюч\w*|не починил\w*|недостат\w*|сорвал\w*",
        template="services-claim",
    ),
    DocumentRule(
        "equipment-rental", "Договор аренды вещи",
        "В договоре можно указать предмет, его состояние, срок аренды, плату и порядок возврата.",
        r"договор\w* (?:аренды|найма) (?:инструмент\w*|оборудован\w*|вещ\w*|инвентар\w*)",
        r"инструмент\w*|оборудован\w*|перфоратор\w*|дрел\w*|прицеп\w*|"
        r"лестниц\w*|проектор\w*|инвентар\w*|велосипед\w*|вещ\w*|штатив\w*|фотоаппарат\w*",
        r"аренд\w*|прокат\w*|напрокат|взять (?:\w+ ){0,4}на время|"
        r"сда(?:ть|ю|вать) (?:\w+ ){0,4}(?:за плату|на выходные)|"
        r"беру (?:\w+ ){0,4}на (?:один вечер|выходные|один день)|"
        r"попользова\w* (?:\w+ ){0,4}(?:за плату|за деньги)",
        r"бесплатн\w*|безвозмездн\w*|не возвращ\w*|не отдает",
        "equipment-rental",
    ),
    DocumentRule(
        "annual-leave", "Заявление о предоставлении трудового отпуска",
        "Укажите даты трудового отпуска по графику или согласуйте их с нанимателем.",
        r"заявлени\w* (?:на (?:трудов\w* |ежегодн\w* )?отпуск|о предоставлени\w* (?:трудов\w* )?отпуск\w*)",
        r"отпуск\w*",
        r"хочу|планирую|взять|оформить|уйти|трудов\w*|ежегодн\w*|нанимател\w*|работодател\w*",
        r"за свой счет|без сохранения|по уходу|беременности|не выплат\w* отпускн\w*",
        "annual-leave",
    ),
)


def _pattern(terms):
    return re.compile(r"\b(?:" + terms + r")\b") if terms else None


BY_KEY = {rule.key: rule for rule in RULES}
PATTERNS = tuple((rule, _pattern(rule.named), _pattern(rule.topic),
                  _pattern(rule.intent), _pattern(rule.excluded)) for rule in RULES if rule.named)
SPECIAL_SALE = _pattern(r"(?:купить|продать|продаю|куплю|покупаю|купли продажи|продаж\w*) (?:\w+ ){0,4}"
                        r"(?:квартир\w*|недвижим\w*|участ\w*|гараж\w*|машин\w*|автомобил\w*|авто|дом)")
RELATED_RULES = {
    "apartment-handover": "apartment-rental",
    "services-claim": "consumer-claim",
}

LOAN_CONTEXTS = {"loan", "loan-dispute"}
LOAN_TOPIC = _pattern(
    r"в долг|взайм\w*|заем\w*|займ\w*|одолж\w*|расписк\w* (?:о получени\w* денег|о займе|на долг)|"
    r"заня(?:ть|л\w*) (?:\w+ ){0,3}(?:денег|деньг\w*|рубл\w*)|"
    r"(?:просит|попросил\w*) денег|долг\w* вернуть|вернуть долг\w*|"
    r"деньги (?:уже )?(?:получен\w*|передан\w*|одолжен\w*)"
)
LOAN_PLANNED = _pattern(
    r"одолжить|занять (?:\w+ ){0,3}(?:денег|деньг\w*|рубл\w*)|договор\w* займа|оформить заем|"
    r"(?:просят|просит|просил\w*|попросил\w*|дать|взять|передать|перевести) (?:\w+ ){0,6}(?:в долг|взаймы)|"
    r"(?:просят|просит|попросил\w*) (?:\w+ ){0,3}(?:денег|деньг\w*) (?:до зарплаты|с возвратом)|"
    r"(?:еще |пока )?не (?:дал\w*|давал\w*|передал\w*|перевел\w*|получил\w*)|"
    r"только (?:планир\w*|собира\w*|обсужда\w*)|(?:еще|пока) не передавал\w*"
)
LOAN_PAID = _pattern(
    r"одолжил\w*|"
    r"(?:дал\w*|давал\w*|взял\w*|получил\w*|передал\w*|перевел\w*|отдал\w*) (?:\w+ ){0,6}(?:в долг|взаймы|деньги|денег)|"
    r"деньги (?:уже )?(?:получил\w*|получен\w*|передал\w*|передан\w*|перевел\w*|переведен\w*|одолжен\w*)|"
    r"уже (?:дал\w*|взял\w*|передал\w*|перевел\w*|получил\w*)"
)
LOAN_RECEIPT = _pattern(r"расписк\w*")
LOAN_DISPUTE = _pattern(
    r"не (?:возвращ\w*|вернул\w*|отдает)|отказ\w* (?:вернуть|возвращ\w*)|"
    r"срок (?:возврата )?(?:уже )?(?:прошел|вышел|истек)|просроч\w*|взыск\w*"
)
LOAN_DECLINED = _pattern(r"не (?:хочу|буду|могу) (?:брать|давать|давать в долг|одалживать|давать денег)|не давать в долг")
LOAN_RECEIPT_LIMITS = _pattern(r"процентн\w* заем\w*|под процент\w*|доллар\w*|евро|"
                              r"расписк\w* о погашени\w*|вернул\w* долг\w*")
LOAN_BANK_TRANSFER = _pattern(r"перевел\w*|переводом|на карту|на карточку|картой|безналичн\w*")

PURCHASE_ISSUE = _pattern(
    r"вернуть (?:\w+ ){0,3}(?:товар\w*|покупк\w*|покупку)\b|возврат\w* товар\w*|"
    r"обменять (?:\w+ ){0,3}(?:товар\w*|покупк\w*)|сдать товар\w* обратно"
)
PURCHASE_FAULT = _pattern(
    r"сломал\w*|не работает|не включа\w*|брак\w*|дефект\w*|неисправ\w*|"
    r"трещин\w*|недостат\w*|потек\w*|течет|порвал\w*|не заряжа\w*"
)
PURCHASE_INTACT = _pattern(
    r"исправн\w*|не подош\w*|не подход\w*|размер|передума\w*|"
    r"надлежащ\w* качеств\w*|без брака|без дефект\w*|брака нет|не сломал\w*|цел\w*"
)
WORK_DOCUMENT = _pattern(r"(?:заявлени\w*|документ\w*|бумаг\w*) (?:\w+ ){0,4}"
                         r"(?:на работ\w*|работодател\w*|нанимател\w*|начальник\w*)")
WORK_UNSUPPORTED = _pattern(r"за свой счет|без сохранения|по уходу за ребенк\w*|"
                            r"декрет\w*|не выплат\w* отпускн\w*|больничн\w*|командировк\w*")
EMPLOYER_DISMISSAL = _pattern(r"меня увольня\w*|не хочу увольня\w*|не хочу уволиться|"
                              r"уволил\w* меня|заставля\w* уволиться")
HOUSING_CONTEXT = _pattern(r"квартир\w*|дом\w*|жиль\w*|съем\w*|засел\w*|выез\w*|"
                           r"найм\w*|аренд\w*")
WARRANTY_QUESTION = _pattern(r"гарантийн\w* талон\w*|гарантийк\w*|документ\w* (?:о|на) гаранти\w*")
OTHER_TOPIC = _pattern(r"как дела|какая (?:будет )?погода|расскажи анекдот|"
                       r"что (?:сегодня )?приготовить на ужин")

OUTSIDE_CATALOG = (
    (_pattern(r"развестись|расторг\w* брак\w*|"
              r"(?:подать|подавать|оформить|взыскать|попросить|нужн\w*|хочу) (?:\w+ ){0,3}(?:развод\w*|алименты|алиментов)|"
              r"опек\w* над ребенк\w*|лишени\w* родительск\w* прав"),
     "По семейным вопросам, включая развод и алименты, готовых форм в каталоге пока нет."),
    (_pattern(r"потерял\w* паспорт\w*|восстановить паспорт\w*|заявлени\w* на наследств\w*|"
              r"вступить в наследств\w*|оформ\w* наследств\w*|доверенност\w*|"
              r"налогов\w* деклараци\w*|обжал\w* штраф\w*"),
     "В каталоге пока нет формы для этой процедуры. Если задача связана с покупкой, жильём или работой, "
     "опишите, какой документ вам нужно подготовить."),
)
OUTSIDE_MESSAGES = {
    "unsupported-family": OUTSIDE_CATALOG[0][1],
    "unsupported-property": "Для сделки с недвижимостью или автомобилем нужна отдельная форма договора купли-продажи. "
                            "В каталоге есть форма для обычной движимой вещи.",
    "unsupported-dispute": "Похоже, спор уже возник. Уточните, что стороны согласовали, "
                           "какие документы есть и какого результата вы хотите.",
    "unsupported-other": OUTSIDE_CATALOG[1][1],
}
SUGGESTED_TOPICS = ("Хочу вернуть покупку", "Хочу снять квартиру", "Нужен документ для работы")


@dataclass(frozen=True)
class Recommendation:
    documents: Tuple[DocumentRule, ...] = ()
    clarification: str = ""
    topic: str = ""
    replies: Tuple[str, ...] = ()


def _buying_followup(text):
    with_fault = re.sub(
        r"\b(?:не сломал\w*|без (?:брака|дефект\w*|недостат\w*)|(?:брака|дефект\w*|недостат\w*) нет)\b",
        "", text,
    )
    if PURCHASE_FAULT.search(with_fault) or re.search(r"\b(?:бракован\w*|поврежден\w*)\b", with_fault):
        return Recommendation((BY_KEY["consumer-claim"],), topic="purchase-condition")
    if PURCHASE_INTACT.search(text):
        return Recommendation((BY_KEY["quality-goods-return"],), topic="purchase-condition")
    return Recommendation(
        clarification="У покупки есть недостаток или исправный товар просто не подошёл?",
        topic="purchase-condition",
        replies=("У товара есть недостаток", "Товар исправный, не подошёл размер"),
    )


def _semantic_recommendation(description, text, excluded_keys):
    ranking = rank_intents(description)
    if len(ranking) < 2:
        return None
    (key, score), (runner_up, second_score) = ranking[:2]
    if score < 0.61 or key in excluded_keys:
        return None
    if score - second_score < 0.055:
        pair = {key, runner_up}
        if pair == {"consumer-claim", "quality-goods-return"}:
            return _buying_followup("")
        if pair == {"apartment-rental", "apartment-handover"}:
            return _housing_question()
        if pair == {"services-agreement", "services-claim"}:
            return Recommendation(clarification="Услугу ещё предстоит заказать или результат уже не устроил?",
                                  replies=("Хочу заказать услугу", "Услугу сделали некачественно"))
        return None
    if key in OUTSIDE_MESSAGES:
        return Recommendation(clarification=OUTSIDE_MESSAGES[key])
    if key == "loan-receipt":
        if LOAN_BANK_TRANSFER.search(text):
            return _loan_recommendation("Деньги уже перевёл в долг на карту", "")
        return Recommendation(
            clarification="Деньги уже передали наличными или перечислили на счёт?",
            topic="loan",
            replies=("Уже передал наличными", "Уже перевёл"),
        )
    if key == "loan-agreement":
        if score < 0.70:
            return None
        return _loan_recommendation("Хочу дать деньги в долг", "")
    if key == "apartment-handover" and not HOUSING_CONTEXT.search(text):
        return Recommendation(clarification="Уточните, что и кому нужно передать. "
                              "Если речь о квартире, можно оформить акт передачи.",
                              replies=("Нужен акт приёма-передачи квартиры",))
    if key == "consumer-claim" and PURCHASE_INTACT.search(text):
        return Recommendation(
            clarification="Вы хотите вернуть исправную покупку или обнаружили недостаток?",
            topic="purchase-condition",
            replies=("Товар исправный, хочу его вернуть", "У товара есть недостаток"),
        )
    topic = "purchase-condition" if key in {"consumer-claim", "quality-goods-return"} else ""
    rule = BY_KEY.get(key)
    return Recommendation((rule,), topic=topic) if rule else None


def _housing_question():
    return Recommendation(
        clarification="Что вы хотите сделать с жильём?",
        replies=("Хочу снять квартиру", "Хочу сдать квартиру", "Нужен акт приёма-передачи квартиры"),
    )


def _loan_recommendation(text, previous_topic):
    status_in_context = any(pattern.search(text) for pattern in (LOAN_PLANNED, LOAN_PAID, LOAN_DISPUTE, LOAN_RECEIPT))
    if not LOAN_TOPIC.search(text) and not (previous_topic in LOAN_CONTEXTS and status_in_context):
        return None
    if LOAN_DECLINED.search(text):
        return Recommendation(clarification="Уточните, что вы хотите оформить и о чём уже договорились.")
    if LOAN_DISPUTE.search(text) or (previous_topic == "loan-dispute" and not LOAN_PLANNED.search(text)):
        return Recommendation(
            clarification="Речь идёт о возврате уже выданного займа. Для подбора документа важны "
                          "срок возврата и подтверждение передачи денег. "
                          "Была ли расписка, договор или банковский перевод?",
            topic="loan-dispute",
        )
    already_paid = LOAN_PAID.search(text) and not re.search(
        r"\bне (?:дал\w*|давал\w*|передал\w*|передавал\w*|перевел\w*|получил\w*)\b", text
    )
    still_planning = LOAN_PLANNED.search(text)
    if already_paid or (LOAN_RECEIPT.search(text) and not still_planning):
        if LOAN_BANK_TRANSFER.search(text):
            return Recommendation(clarification="Сохраните подтверждение перевода. Расписка в каталоге "
                                  "предназначена для наличных. Хотите оформить условия возврата "
                                  "или срок возврата уже прошёл?",
                                  topic="loan", replies=("Срок возврата уже прошёл",))
        if LOAN_RECEIPT_LIMITS.search(text):
            return Recommendation(clarification="Уточните сумму, валюту, наличие процентов и что именно нужно подтвердить.",
                                  topic="loan")
        return Recommendation((BY_KEY["loan-receipt"],), topic="loan")
    if still_planning:
        if LOAN_RECEIPT_LIMITS.search(text):
            return Recommendation(clarification="Уточните сумму, валюту и условия процентов по будущему займу.",
                                  topic="loan")
        return Recommendation(
            (BY_KEY["loan-agreement"],), topic="loan",
            replies=("Уже передал наличными", "Уже перевёл", "Срок возврата прошёл"),
        )
    return Recommendation(
        clarification="Деньги уже передали, только планируете дать в долг или срок возврата прошёл?",
        topic="loan",
        replies=("Только планирую дать в долг", "Деньги уже передал", "Деньги не возвращают"),
    )


def recommend_document(description, previous_topic=""):
    """Подбирает документы и задаёт вопрос, когда для ответа нужны детали."""
    normalized = re.sub(r"[^\w]+", " ", description.casefold().replace("ё", "е")).strip()
    if OTHER_TOPIC.fullmatch(normalized) or re.fullmatch(
        r"привет(?:ик)?|здравствуй(?:те)?|добрый (?:день|вечер)|доброе утро|"
        r"что (?:ты|вы) уме(?:ешь|ете)|что тут можно сделать", normalized,
    ):
        return Recommendation(
            clarification="Я помогу подобрать форму для покупки, услуги, жилья, работы или обращения. "
                          "Расскажите, что произошло, или выберите пример.",
            replies=SUGGESTED_TOPICS,
        )
    for boundary, message in OUTSIDE_CATALOG:
        if boundary.search(normalized):
            return Recommendation(clarification=message)
    special_sale = SPECIAL_SALE.search(normalized) and not re.search(r"\bстиральн\w* машин\w*\b", normalized)
    matches = []
    blocked = set()
    excluded_keys = set()
    for rule, named, topic, intent, excluded in PATTERNS:
        is_excluded = excluded and excluded.search(normalized)
        if is_excluded:
            excluded_keys.add(rule.key)
        if rule.key == "sale-agreement" and special_sale:
            continue
        score = 2 if named.search(normalized) else int(
            bool(topic.search(normalized) and intent.search(normalized))
        )
        if not score:
            continue
        if is_excluded:
            blocked.add(rule.key)
        else:
            matches.append((score, rule))

    if matches:
        matched_keys = {rule.key for _, rule in matches}
        inferred_duplicates = {RELATED_RULES[key] for key in matched_keys.intersection(RELATED_RULES)}
        matches = [(score, rule) for score, rule in matches
                   if score == 2 or rule.key not in inferred_duplicates]
        matches.sort(key=lambda match: match[0], reverse=True)
    loan = _loan_recommendation(normalized, previous_topic if not matches else "")
    if loan and loan.documents:
        return Recommendation(loan.documents + tuple(rule for _, rule in matches),
                              topic=loan.topic, replies=loan.replies)
    if matches:
        documents = tuple(rule for _, rule in matches)
        purchase_topic = "purchase-condition" if documents[0].key in {"consumer-claim", "quality-goods-return"} else ""
        return Recommendation(documents, topic=purchase_topic)
    if loan:
        return loan
    if special_sale:
        return Recommendation(clarification=OUTSIDE_MESSAGES["unsupported-property"])
    if EMPLOYER_DISMISSAL.search(normalized) or "resignation" in blocked:
        return Recommendation(clarification=(
            "Уточните, какой у вас трудовой договор, кто хочет прекратить работу "
            "и как вы планируете оформить увольнение."
        ))
    if blocked.intersection({"apartment-rental", "sale-agreement", "services-agreement"}):
        return Recommendation(clarification=(
            "Уточните, предстоит ли заключить соглашение или уже возник спор по его исполнению. "
            "Опишите, что произошло и какого результата вы хотите."
        ))
    if WORK_UNSUPPORTED.search(normalized):
        return Recommendation(clarification="Для этой ситуации на работе в каталоге пока нет готовой формы. "
                              "Есть заявления на трудовой отпуск, увольнение и выдачу справки.")
    if WARRANTY_QUESTION.search(normalized):
        return Recommendation(clarification="Вам нужен гарантийный талон или вы хотите предъявить "
                              "претензию из-за недостатка товара?",
                              topic="purchase-condition",
                              replies=("У товара есть недостаток",))
    if PURCHASE_ISSUE.search(normalized) or (
        previous_topic == "purchase-condition" and len(normalized.split()) <= 12
        and (PURCHASE_FAULT.search(normalized) or PURCHASE_INTACT.search(normalized))
    ):
        return _buying_followup(normalized)
    if WORK_DOCUMENT.search(normalized) or normalized == "нужен документ для работы":
        return Recommendation(clarification="О какой задаче на работе речь?",
                              replies=("Хочу взять трудовой отпуск", "Нужна справка с места работы",
                                       "Хочу уволиться по своему желанию"))
    if not blocked:
        semantic = _semantic_recommendation(description, normalized, excluded_keys)
        if semantic:
            return semantic
    if PATTERNS[0][2].search(normalized):
        return _housing_question()
    return Recommendation(
        clarification="Уточните, что произошло, кто участвует и какого результата вы хотите. "
                      "Можно написать одной фразой или выбрать похожий пример.",
        replies=SUGGESTED_TOPICS,
    )
