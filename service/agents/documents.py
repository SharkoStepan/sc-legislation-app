import logging
import threading

import sc_client.client as client
from sc_client.client import is_connected
from sc_client.constants import sc_types
from sc_client.constants.common import ScEventType
from sc_client.models import ScEventSubscriptionParams, ScIdtfResolveParams, ScTemplate

from service.exceptions import AgentError, ScServerError
from service.utils.ostis_utils import create_link, get_node

ACTION_CHECK = "action_document_check"
ACTION_GENERATE = "action_document_generate"
TIMEOUT = 30
logger = logging.getLogger(__name__)


def _resolve(idtf):
    address = client.resolve_keynodes(ScIdtfResolveParams(idtf=idtf))[0]
    if not address:
        raise AgentError(500, f"Узел OSTIS отсутствует: {idtf}")
    return address


def _serialize(values: dict) -> str:
    lines = []
    for key, value in values.items():
        clean = str(value).replace("\r", " ").replace("\n", " ").strip()
        lines.append(f"{key}={clean}")
    return "\n".join(lines)


def _find_result(action_node, nrel_result):
    templ = ScTemplate()
    templ.quintuple(
        action_node,
        sc_types.EDGE_D_COMMON_VAR,
        sc_types.NODE_VAR_STRUCT >> "_res_struct",
        sc_types.EDGE_ACCESS_VAR_POS_PERM,
        nrel_result,
    )
    templ.triple("_res_struct", sc_types.EDGE_ACCESS_VAR_POS_PERM, sc_types.LINK_VAR >> "_res_link")
    found = client.search_by_template(templ)
    if found:
        return found[0].get("_res_struct"), found[0].get("_res_link")
    return ()


class OstisDocumentAgent:
    """Вызов sc-агентов проверки данных и генерации юридических документов."""

    def _run_action(self, action_name: str, doc_type_idtf: str, values: dict) -> str | None:
        if not is_connected():
            raise ScServerError()

        action_class = _resolve(action_name)
        initiated = _resolve("action_initiated")
        succ = _resolve("action_finished_successfully")
        unsucc = _resolve("action_finished_unsuccessfully")
        err = _resolve("action_finished_with_error")
        nrel_result = _resolve("nrel_result")
        rrel_1 = _resolve("rrel_1")
        rrel_2 = _resolve("rrel_2")
        doc_type = _resolve(doc_type_idtf)

        done = threading.Event()
        status = None

        def on_event(_src, _connector, target):
            nonlocal status
            if target in (succ, unsucc, err):
                status = target
                done.set()

        subscriptions = []
        temporary = []
        try:
            values_link = create_link(client, _serialize(values))
            temporary.append(values_link)
            main_node = get_node(client)
            temporary.append(main_node)
            template = ScTemplate()
            template.quintuple(
                main_node >> "_main_node", sc_types.EDGE_ACCESS_VAR_POS_PERM, doc_type,
                sc_types.EDGE_ACCESS_VAR_POS_PERM, rrel_1,
            )
            template.quintuple(
                "_main_node", sc_types.EDGE_ACCESS_VAR_POS_PERM, values_link,
                sc_types.EDGE_ACCESS_VAR_POS_PERM, rrel_2,
            )
            template.triple(action_class, sc_types.EDGE_ACCESS_VAR_POS_PERM, "_main_node")
            template.triple(initiated, sc_types.EDGE_ACCESS_VAR_POS_PERM, "_main_node")
            subscriptions = client.create_elementary_event_subscriptions(
                ScEventSubscriptionParams(main_node, ScEventType.AFTER_GENERATE_INCOMING_ARC, on_event)
            )
            client.generate_by_template(template)
            if not done.wait(timeout=TIMEOUT):
                raise AgentError(524, "Превышено время ожидания агента")
            if status == err:
                raise AgentError(500, "Агент завершился с ошибкой")
            if status == unsucc:
                return None

            result = _find_result(main_node, nrel_result)
            if not result:
                raise AgentError(500, "Агент не вернул результат")
            temporary.extend(result)
            content = client.get_link_content(result[1])
            if not content or not content[0].data:
                raise AgentError(500, "Агент вернул пустой результат")
            return str(content[0].data)
        finally:
            if subscriptions:
                try:
                    client.destroy_elementary_event_subscriptions(*subscriptions)
                except Exception:
                    logger.warning("Не удалось снять подписку агента документов")
            if temporary:
                try:
                    client.erase_elements(*temporary)
                except Exception:
                    logger.warning("Не удалось удалить временные элементы агента документов")

    def check(self, doc_type_idtf: str, values: dict) -> list:
        """Возвращает список ключей недостающих полей (пустой, если всё заполнено)."""
        text = self._run_action(ACTION_CHECK, doc_type_idtf, values)
        if text is None:
            raise AgentError(500, "Агент проверки завершился с ошибкой")
        return [] if text == "OK" else text.splitlines()

    def generate(self, doc_type_idtf: str, values: dict):
        """Возвращает текст документа или None, если агент завершился неуспешно."""
        return self._run_action(ACTION_GENERATE, doc_type_idtf, values)
