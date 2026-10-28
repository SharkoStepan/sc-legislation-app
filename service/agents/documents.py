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


def _resolve(idtf, sc_type=sc_types.NODE_CONST_CLASS):
    return client.resolve_keynodes(ScIdtfResolveParams(idtf=idtf, type=sc_type))[0]


def _serialize(values: dict) -> str:
    lines = []
    for key, value in values.items():
        clean = str(value).replace("\r", " ").replace("\n", " ").strip()
        lines.append(f"{key}={clean}")
    return "\n".join(lines)


def _read_result_text(action_node, nrel_result) -> str:
    templ = ScTemplate()
    templ.triple_with_relation(
        action_node,
        sc_types.EDGE_D_COMMON_VAR,
        sc_types.NODE_VAR_STRUCT >> "_res_struct",
        sc_types.EDGE_ACCESS_VAR_POS_PERM,
        nrel_result,
    )
    templ.triple("_res_struct", sc_types.EDGE_ACCESS_VAR_POS_PERM, sc_types.LINK_VAR >> "_res_link")
    found = client.template_search(templ)
    if not found:
        return ""
    content = client.get_link_content(found[0].get("_res_link"))
    return str(content[0].data) if content else ""


class OstisDocumentAgent:
    """Вызов sc-агентов проверки данных и генерации юридических документов."""

    def _run_action(self, action_name: str, doc_type_idtf: str, values: dict) -> dict:
        if not is_connected():
            raise ScServerError()

        action_class = _resolve(action_name)
        initiated = _resolve("action_initiated")
        succ = _resolve("action_finished_successfully")
        unsucc = _resolve("action_finished_unsuccessfully")
        err = _resolve("action_finished_with_error")
        nrel_result = _resolve("nrel_result")
        rrel_1 = _resolve("rrel_1", sc_types.NODE_CONST_ROLE)
        rrel_2 = _resolve("rrel_2", sc_types.NODE_CONST_ROLE)
        doc_type = _resolve(doc_type_idtf, sc_types.NODE_CONST)

        values_link = create_link(client, _serialize(values))
        main_node = get_node(client)

        template = ScTemplate()
        template.triple_with_relation(
            main_node >> "_main_node",
            sc_types.EDGE_ACCESS_VAR_POS_PERM,
            doc_type,
            sc_types.EDGE_ACCESS_VAR_POS_PERM,
            rrel_1,
        )
        template.triple_with_relation(
            "_main_node",
            sc_types.EDGE_ACCESS_VAR_POS_PERM,
            values_link,
            sc_types.EDGE_ACCESS_VAR_POS_PERM,
            rrel_2,
        )
        template.triple(action_class, sc_types.EDGE_ACCESS_VAR_POS_PERM, "_main_node")
        template.triple(initiated, sc_types.EDGE_ACCESS_VAR_POS_PERM, "_main_node")

        done = threading.Event()
        state = {"ok": False, "text": "", "error": None}

        def on_event(src, connector, trg):
            if trg.value not in (succ.value, unsucc.value, err.value):
                return
            try:
                state["ok"] = trg.value == succ.value
                if state["ok"]:
                    state["text"] = _read_result_text(src, nrel_result)
            except Exception as exc:
                state["error"] = str(exc)
            finally:
                done.set()

        client.events_create(
            ScEventSubscriptionParams(main_node, ScEventType.AFTER_GENERATE_INCOMING_ARC, on_event)
        )
        client.template_generate(template)

        if not done.wait(timeout=TIMEOUT):
            raise AgentError(524, "Timeout")
        if state["error"]:
            raise AgentError(500, state["error"])
        return state

    def check(self, doc_type_idtf: str, values: dict) -> list:
        """Возвращает список ключей недостающих полей (пустой, если всё заполнено)."""
        state = self._run_action(ACTION_CHECK, doc_type_idtf, values)
        if not state["ok"]:
            raise AgentError(500, "Агент проверки завершился с ошибкой")
        text = state["text"].strip()
        return [] if text in ("", "OK") else text.splitlines()

    def generate(self, doc_type_idtf: str, values: dict):
        """Возвращает текст документа или None, если агент завершился неуспешно."""
        state = self._run_action(ACTION_GENERATE, doc_type_idtf, values)
        return state["text"] if state["ok"] else None