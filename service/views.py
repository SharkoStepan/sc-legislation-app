from flask import abort, current_app, make_response, send_file
from .utils.document_extraction import ExtractionError, extract_fields
from .utils.document_recommendation import recommend_document
from .utils.document_speech import (
    MAX_VOICE_BYTES, VOICE_RATE, VOICE_SECONDS, InvalidVoiceRecording,
    VoiceUnavailable, transcribe_voice, voice_available,
)
from .utils.document_forms import (
    CATALOG_GROUPS, DOCUMENT_FORMS, DESCRIPTION_LIMIT, FIELD_LIMIT, field_value, values_for_document,
)
from .utils.docx_export import build_docx
from .services import check_document, generate_document
from flask import Blueprint ,request ,render_template ,redirect ,url_for ,flash ,session, jsonify 
from flask_login import login_user ,logout_user ,login_required ,current_user 
from .utils.view_history_db import save_topic_view, get_recent_viewed_topic_ids
from sc_client .client import get_link_content ,search_by_template 
from sc_client .models import ScAddr ,ScIdtfResolveParams ,ScTemplate 
from werkzeug.exceptions import RequestEntityTooLarge
from .utils.recommendation import build_recommendations, build_personalized_recommendations, search_topics_by_semantics
from .utils.recommendation_feedback_db import save_feedback
from .utils.topic_tags import classify_topic, TAG_OPTIONS
from .utils.topic_tags_db import get_topic_tags, save_topic_tags

from .models import (
find_user_by_username ,
collect_user_info ,
)

from .utils .string_processing import string_processing
from .utils .ostis_utils import get_term_titles ,get_event_by_date
from .utils .article_index import search_articles ,get_article ,get_all_titles
from .utils .news_reader import get_news ,get_news_sources ,get_news_count
from .services import (
auth_agent ,
reg_agent ,
user_request_agent ,
directory_agent ,
add_event_agent ,
delete_event_agent ,
show_event_agent,
get_user_profile,
update_user_profile,
get_user_settings,
update_user_settings,
get_user_history,
add_user_history_entry,
clear_user_history,
get_user_bookmarks,
add_user_bookmark,
delete_user_bookmark,
get_user_notes,
add_user_note,
update_user_note,
delete_user_note
)

from .forms import LoginForm ,RegistrationForm ,AddEventForm 
from .services import (

test_agent_get_question ,
test_agent_get_answers ,
test_agent_save_answer ,
test_agent_check_answer ,
test_agent_delete_old_data ,
test_agent_update_rating 
)

from .services import verification_send_token ,verification_check_token 
from .forms import VerificationForm 
from service .agents .ostis import Ostis ,result 




main =Blueprint ("main",__name__ )

# Endpoints accessible without login or guest mode
_PUBLIC_ENDPOINTS = {
    'main.auth', 'main.reg', 'main.verification',
    'main.resend_code', 'main.guest_mode', 'main.logout',
    'static',
}

@main .before_request
def require_auth_or_guest ():
    """Redirect to login unless authenticated or guest session is active."""
    if request .endpoint in _PUBLIC_ENDPOINTS or request .endpoint is None :
        return
    if not current_user .is_authenticated and not session .get ('guest_mode'):
        return redirect (url_for ('main.auth'))


@main .route ('/guest_mode')
def guest_mode ():
    """Start a read-only guest session."""
    session ['guest_mode']=True
    return redirect (url_for ('main.requests'))


@main .route ("/index")
@login_required 
def index ():
    return "Hello world!"

@main .route ("/protected")
@login_required 
def protected ():
    return "Только для авторизованных"

@main .route ("/about")
def about ():
    """
    Метод для реализации ендпоинта, который выводит текущего пользователя
    :return: Разметка страницы
    """
    users =get_term_titles ()
    print (users )
    return f"<pre>{str (current_user )}</pre>"

@main .route ('/auth',methods =['GET','POST'])
def auth ():
    """Аутентификация (вход)"""
    if current_user .is_authenticated :
        return redirect (url_for ('main.directory'))

    form =LoginForm ()

    if form .validate_on_submit ():
        email =form .email .data 
        password =form .password .data 


        auth_response =auth_agent (email ,password )

        if auth_response ['status']=='Valid':

            user =find_user_by_username (email )

            if user :
                login_user (user )
                flash ('Вход выполнен успешно!','success')
                return redirect (url_for ('main.directory'))
            else :
                flash ('Пользователь не найден. Возможно, email не подтвержден.','error')
        else :
            flash ('Неверный email или пароль','error')

    return render_template ('authorization.html',form =form )


@main .route ("/reg",methods =['GET','POST'])
def reg ():
    """
    Метод для реализации эндпоинта регистрации
    :return: Разметка страницы
    """
    if current_user .is_authenticated :
        return redirect (url_for ('main.directory'))

    form =RegistrationForm ()

    if form .validate_on_submit ():

        if form .user_type .data =='specialist':
            if not all ([form .full_name .data ,form .gender .data ,
            form .age .data ,form .experience .data ,form .field .data ]):
                flash ('Для специалиста необходимо заполнить все дополнительные поля','error')
                return render_template ('registration.html',form =form )


        reg_response =reg_agent (
        email =form .email .data ,
        password =form .password .data ,
        password_conf =form .password_conf .data ,
        user_type =form .user_type .data ,
        full_name =form .full_name .data if form .user_type .data =='specialist'else None ,
        gender =form .gender .data if form .user_type .data =='specialist'else None ,
        age =str (form .age .data )if form .user_type .data =='specialist'and form .age .data else None ,
        experience =str (form .experience .data )if form .user_type .data =='specialist'and form .experience .data else None ,
        field =form .field .data if form .user_type .data =='specialist'else None 
        )

        if reg_response ["status"]=="Valid":

            session ['verification_email']=form .email .data 
            session ['user_type']=form .user_type .data 
            flash ('Регистрация успешна! Код подтверждения отправлен на ваш email','success')
            return redirect (url_for ('main.verification'))
        else :
            flash (f'Ошибка регистрации: {reg_response .get ("message","Неизвестная ошибка")}','error')

    return render_template ('registration.html',form =form )

@main .route ('/verification',methods =['GET','POST'])
def verification ():
    """Верификация email с кодом из письма"""
    form =VerificationForm ()


    email =session .get ('verification_email')

    if not email :
        flash ('Сессия истекла. Пожалуйста, войдите заново.','error')
        return redirect (url_for ('main.auth'))


    form .email .data =email 

    if form .validate_on_submit ():
        token =form .token .data 

        try :

            result =verification_check_token (email ,token )


            status =str (result .get ('status','')).lower ()


            if 'verified'in status or 'valid'in status or 'success'in status :
                flash ('Email успешно подтвержден!','success')


                user_type =session .get ('user_type','user')


                user =find_user_by_username (email )
                if user :
                    login_user (user )


                session .pop ('verification_email',None )
                session .pop ('user_type',None )


                if user_type =='specialist':
                    flash ('Пожалуйста, пройдите тест для подтверждения квалификации.','info')
                    return redirect (url_for ('main.test_page'))
                else :
                    return redirect (url_for ('main.directory'))
            else :
                flash (f'Неверный код подтверждения.','error')

        except Exception as e :
            flash (f'Ошибка при проверке кода: {str (e )}','error')

    return render_template ('verification.html',form =form ,email =email )

@main .route ('/resend_code',methods =['GET'])
def resend_code ():
    """Повторная отправка кода"""
    email =session .get ('verification_email')

    if not email :
        flash ('Сессия истекла. Пожалуйста, зарегистрируйтесь снова.','error')
        return redirect (url_for ('main.reg'))


    send_response =verification_send_token (email )

    if send_response ['status']=='TokenSent':
        flash (f'Новый код отправлен на {email }','success')
    else :
        flash ('Ошибка отправки кода. Попробуйте позже.','error')

    return redirect (url_for ('main.verification'))


@main .route ("/logout")
def logout ():
    """
    Метод для реализации эндпоинта выхода с профиля
    :return: Разметка страницы
    """
    logout_user ()
    return redirect (url_for ('main.auth'))

@main .route ("/show_calendar")
@login_required 
def show_calendar ():
    """
    Метод для реализации эндпоинта календаря
    :return: Разметка страницы
    """

    user =current_user .username 

    selected_date =request .args .get ("selected_date")
    events =get_event_by_date (selected_date ,user )if selected_date else []

    return render_template (
    "calendar.html",
    events =events .events if events else [],
    form =AddEventForm (),
    selected_date =selected_date 
    )


@main .route ("/add_event",methods =["POST"])
@login_required 
def add_event ():
    """
    Метод для реализации эндпоинта добавления события
    :return: Разметка страницы
    """
    form =AddEventForm ()
    if form .validate_on_submit ():
        user =get_link_content (current_user .username )[0 ].data 
        add_event_agent (
        user_name =user ,
        event_name =form .title .data ,
        event_date =form .date .data ,
        event_description =form .description .data 
        )
    return redirect (url_for ('main.show_calendar',selected_date =form .date .data ))

@main .route ("/delete_event")
@login_required 
def delete_event ():
    user =get_link_content (current_user .username )[0 ].data 
    event_name =request .args .get ("event_name")
    selected_date =request .args .get ("selected_date")

    delete_event_agent (username =user ,event_name =event_name )

    return redirect (url_for ('main.show_calendar',selected_date =selected_date ))

@main .route ("/requests",methods =['GET','POST'])
def requests ():
    """
    Метод для реализации эндпоинта юридических запросов
    :return: Разметка страницы
    """
    _article_titles =get_all_titles ()
    if request .method =='POST':
        content =request .form .get ("request_entry")
        if content =='':
            flash (f"Для поиска по справочнику требуется ввести текст",category ="empty-text-error")
            return render_template ("requests.html",article_titles =_article_titles )
    else :
        content =request .args .get ('q')

    if content :
        processed_terms =string_processing (content )

        all_results =[]
        all_queries =[]

        for term in processed_terms :
            try :
                response =user_request_agent (content =term )
            except Exception as _req_err :
                print (f"[REQUESTS] agent error for term={term!r}: {_req_err}")
                flash ("Ошибка при обращении к системе. Попробуйте позже.",category ="empty-result-error")
                return render_template ("requests.html",article_titles =_article_titles )

            msg =response .get ("message")
            if not isinstance (msg ,list ):
                # agent returned None or non-list (timeout / not connected)
                continue

            if len (msg )==0 :
                # agent responded but found nothing for this term — keep trying other terms
                continue

            try :
                results =[{
                'term':item .term ,
                'content':item .content ,
                'related_concepts':item .related_concepts ,
                'related_articles':item .related_articles
                }for item in msg ]
            except AttributeError as e :
                print (f"Ошибка формата данных: {e }")
                results =[]

            all_results .extend (results )
            all_queries .append (term )

        if all_results :
            session ['search_query']=", ".join (all_queries )
            session ['search_results']=all_results
            if current_user .is_authenticated :
                try :
                    add_user_history_entry (get_user_login_from_current_user (),'search',session ['search_query'])
                except Exception as _he :
                    print (f"[history] {_he }")
            return redirect (url_for ('main.requests_results'))

        # OSTIS agent returned nothing — fall back to KB file search
        fallback =search_articles (content )
        if fallback :
            session ['search_query']=content
            session ['search_results']=fallback
            if current_user .is_authenticated :
                try :
                    add_user_history_entry (get_user_login_from_current_user (),'search',content )
                except Exception as _he :
                    print (f"[history] {_he }")
            return redirect (url_for ('main.requests_results'))

        flash (f"По вашему запросу ничего не найдено",category ="empty-result-error")
        return render_template ("requests.html",article_titles =_article_titles )

    return render_template ("requests.html",article_titles =_article_titles )

@main .route ("/requests_results")
def requests_results ():
    """
    Метод для реализации эндпоинта просмотра результатов юридических запросов
    :return: Разметка страницы
    """
    query =session .get ('search_query','')
    results =session .get ('search_results',[])

    return render_template ("requests-results.html",
    query =query ,
    results =results )

@main .route ("/article/<article_id>")
def article_view (article_id ):
    """Просмотр полного текста статьи из базы знаний."""
    article =get_article (article_id )
    if article is None :
        flash ("Статья не найдена",category ="empty-result-error")
        return redirect (url_for ('main.requests'))
    referrer =request .referrer
    return render_template (
        "article.html",
        article_id =article ['id'],
        title =article ['title'],
        content =article ['content'],
        referrer =referrer ,
    )

@main .route ("/news")
def news ():
    """Страница новостей законодательства (из RSS pravo.by через SQLite)."""
    source =request .args .get ('source')
    try :
        limit =int (request .args .get ('limit',50))
    except ValueError :
        limit =50
    items =get_news (limit =limit ,source =source )
    sources =get_news_sources ()
    total =get_news_count ()
    return render_template (
        "news.html",
        items =items ,
        sources =sources ,
        selected_source =source ,
        total =total ,
    )

@main .route ("/directory",methods =['GET','POST'])
def directory ():
    """
    Метод для реализации эндпоинта поиска
    :return: Разметка страницы
    """
    term_titles =get_term_titles ()
    if request .method =='POST':
        content =request .form .get ("directory_entry")
        if content =='':
            flash (f"Для поиска по справочнику требуется ввести текст",category ="empty-text-error")
            return render_template ("directory.html",term_titles =term_titles )
        print (content )
        asked =directory_agent (content =content )

        if asked ["message"]is not None :
            session ['search_query']=content 
            session ['search_results']=asked ["message"]
            return redirect (url_for ('main.directory_results'))
        else :
            flash ('Ничего не найдено','warning')
            return render_template ("directory.html",term_titles =term_titles )

    return render_template ("directory.html",term_titles =term_titles )

@main .route ("/directory_results")
def directory_results ():
    """
    Метод для реализации эндпоинта просмотра результатов поиска
    :return: Разметка страницы
    """
    query =session .get ('search_query','')
    results =session .get ('search_results',[])
    return render_template ("directory-results.html",query =query ,results =results )

@main.route("/templates", methods=["GET", "POST"])
def templates():
    description = ""
    error = result = None
    if request.method == "POST":
        request.max_content_length = 65536
        description = request.form.get("description", "").strip()
        if not description or len(description) > DESCRIPTION_LIMIT:
            error = f"Опишите ситуацию. Допустимо до {DESCRIPTION_LIMIT} символов."
            description = description[:DESCRIPTION_LIMIT]
        else:
            result = recommend_document(description, request.form.get("topic", ""))

        if request.accept_mimetypes.best == "application/json":
            response = jsonify(error=error) if error else jsonify(
                answer=render_template("document_answer.html", result=result), topic=result.topic,
            )
            response.headers["Cache-Control"] = "no-store"
            return response, 400 if error else 200

    response = make_response(render_template(
        "document_recommendation.html",
        description=description, result=result, error=error,
        description_limit=DESCRIPTION_LIMIT, voice_enabled=voice_available(),
        voice_rate=VOICE_RATE, voice_seconds=VOICE_SECONDS,
    ))
    response.headers["Cache-Control"] = "no-store"
    return response


@main.route("/templates/catalog")
def document_catalog():
    return render_template("templates.html", documents=DOCUMENT_FORMS, groups=CATALOG_GROUPS)


@main.route("/templates/recommend", methods=["GET", "POST"])
def document_recommendation():
    if request.method == "POST":
        return templates()
    return redirect(url_for("main.templates"))


@main.route("/templates/recommend/transcribe", methods=["POST"])
def document_transcription():
    request.max_content_length = MAX_VOICE_BYTES
    if request.mimetype != "audio/wav":
        return jsonify(error="Для распознавания нужна запись в формате WAV."), 415
    try:
        text = transcribe_voice(request.get_data(cache=False))
    except RequestEntityTooLarge:
        return jsonify(error=f"Запись должна быть не длиннее {VOICE_SECONDS} секунд."), 413
    except InvalidVoiceRecording as exc:
        return jsonify(error=str(exc)), 400
    except VoiceUnavailable as exc:
        return jsonify(error=str(exc)), 503
    if not text:
        return jsonify(error="Речь не распознана. Попробуйте ещё раз или опишите ситуацию текстом."), 422

    response = jsonify(text=text[:DESCRIPTION_LIMIT])
    response.headers["Cache-Control"] = "no-store"
    return response


def get_user_login_from_current_user ():
    """Получает email текущего пользователя"""

    if isinstance (current_user .username ,str ):
        return current_user .username 


    from sc_client .client import get_link_content 
    from sc_client .models import ScAddr 

    if isinstance (current_user .username ,ScAddr ):
        link_content_list =get_link_content (current_user .username )
        return link_content_list [0 ].data 


    return str (current_user .username )

# Возвращение сохранённого тега темы.
def get_or_create_topic_tags(topic_addr: int, title: str, description: str) -> list[dict]:
    """
    Возвращает сохранённые теги темы.
    Если тегов ещё нет, автоматически определяет до 4 тегов и сохраняет их в SQLite.
    """
    saved_tags = get_topic_tags(topic_addr)

    if saved_tags:
        return saved_tags

    detected_tags = classify_topic(title, description)

    save_topic_tags(
        topic_addr=topic_addr,
        tags=detected_tags
    )

    return [
        {
            "key": tag["key"],
            "label": tag["label"],
            "confidence": tag["confidence"],
            "matched_terms": ", ".join(tag.get("matched_terms", [])),
            "is_primary": index == 0,
        }
        for index, tag in enumerate(detected_tags)
    ]

def build_topic_payload(ostis_instance, topic_addr_value):
    topic_addr = topic_addr_value if isinstance(topic_addr_value, ScAddr) else ScAddr(topic_addr_value)

    details = ostis_instance.get_topic_details(topic_addr)
    messages = ostis_instance.get_topic_messages(topic_addr)

    messages_text = " ".join(
        message.get("content", "")
        for message in messages[:3]
    )

    tags = get_or_create_topic_tags(
        topic_addr=topic_addr.value,
        title=details.get("title", ""),
        description=details.get("description", "")
    )

    primary_tag = tags[0] if tags else None

    return {
        "addr": topic_addr.value,
        "title": details.get("title", ""),
        "author": details.get("author", ""),
        "description": details.get("description", ""),
        "messages_text": messages_text,
        "tags": tags,
        "primary_tag": primary_tag,
        "tag_keys": [tag["key"] for tag in tags],
    }


def load_all_topics_with_details(ostis_instance):
    raw_topics = ostis_instance.get_all_topics()
    all_topics = []

    for topic in raw_topics:
        payload = build_topic_payload(ostis_instance, topic["addr"])
        all_topics.append(payload)

    return all_topics

@main .route ("/test")
@login_required 
def test_page ():
    """Страница с тестом"""
    return render_template ("test.html")

@main .route ('/api/test/start',methods =['POST'])
@login_required 
def test_start ():
    """API для запуска теста"""
    try :

        user_email =get_user_login_from_current_user ()

        print (f"DEBUG: user_email = {user_email }")


        result =test_agent_delete_old_data (user_email )

        if result ['status']=='valid':
            return {'success':True ,'message':'Тест запущен'}
        return {'success':False ,'message':result .get ('message','Ошибка')},400 

    except Exception as e :
        print (f"ERROR in test_start: {e }")
        import traceback 
        traceback .print_exc ()
        return {'success':False ,'message':str (e )},500 

@main .route ('/api/test/question',methods =['GET'])
@login_required 
def test_get_question ():
    """API для получения вопроса"""
    try :
        user_email =get_user_login_from_current_user ()
        result =test_agent_get_question (user_email )

        print (f"DEBUG test_get_question result: {result }")

        if result ['status']=='valid':
            question_addr =result .get ('question_addr')
            if not question_addr :
                return {'success':False ,'message':'Нет вопросов'},404 

            import sc_client .client as client 
            from sc_client .models import ScIdtfResolveParams ,ScTemplate 
            from sc_client .constants import sc_types 


            nrel_content =client .resolve_keynodes (
            ScIdtfResolveParams (idtf ="nrel_content",type =sc_types .NODE_CONST_NOROLE )
            )[0 ]


            content_template =ScTemplate ()
            content_template .quintuple (
            question_addr ,
            sc_types .EDGE_D_COMMON_VAR ,
            sc_types .LINK_VAR >>"content_link",
            sc_types .EDGE_ACCESS_VAR_POS_PERM ,
            nrel_content 
            )

            content_result =client .template_search (content_template )
            question_text =str (question_addr .value )

            if content_result and len (content_result )>0 :
                content_link =content_result [0 ].get ("content_link")
                content_data =client .get_link_content (content_link )
                if content_data :
                    question_text =content_data [0 ].data 

            return {
            'success':True ,
            'question':{
            'id':str (question_addr .value ),
            'text':question_text ,
            'addr':str (question_addr .value )
            }
            },200 
        else :
            return {'success':False ,'message':result .get ('message','Ошибка')},404 

    except Exception as e :
        print (f"ERROR in test_get_question: {e }")
        import traceback 
        traceback .print_exc ()
        return {'success':False ,'message':str (e )},500 

@main .route ('/api/test/answer',methods =['POST'])
@login_required 
def test_save_answer ():
    """API для сохранения ответа"""
    try :
        data =request .get_json ()
        question_id =data .get ('question_id')
        answer_id =data .get ('answer_id')
        user_email =get_user_login_from_current_user ()

        from sc_client .models import ScAddr 
        answer_addr =ScAddr (int (answer_id ))


        save_result =test_agent_save_answer (answer_addr ,user_email )

        if save_result ['status']=='valid':
            question_addr =ScAddr (int (question_id ))
            check_result =test_agent_check_answer (question_addr ,user_email )


            is_correct =check_result .get ('is_correct',False )
            print (f"DEBUG: Question {question_id }, is_correct = {is_correct }")

            return {'success':True ,'is_correct':is_correct },200 
        else :
            return {'success':False ,'message':'Ошибка сохранения ответа'},400 
    except Exception as e :
        print (f"Error in save_answer: {e }")
        import traceback 
        traceback .print_exc ()
        return {'success':False ,'message':str (e )},400 

@main .route ('/api/test/rating',methods =['GET'])
@login_required 
def test_get_rating ():
    """API для получения ранга"""
    user_email =get_user_login_from_current_user ()
    result =test_agent_update_rating (user_email )
    if result ['status']=='valid':

        return {'success':True ,'rating':result .get ('rating','первый ранг')},200 
    return {'success':False ,'message':'Ошибка получения ранга'},400 

@main .route ('/api/test/finish',methods =['POST'])
@login_required 
def test_finish ():
    """API для завершения теста"""
    user_email =get_user_login_from_current_user ()
    result =test_agent_update_rating (user_email )
    if result ['status']=='valid':
        return {
        'success':True ,
        'rating':result .get ('rating','первый ранг'),
        'message':'Тест завершен!'
        },200 
    return {'success':False ,'message':'Ошибка завершения теста'},400 

@main .route ("/api/test/answers/<question_id>",methods =["GET"])
@login_required 
def test_get_answers (question_id ):
    """API: Получить варианты ответов для вопроса"""
    try :
        import sc_client .client as client 
        from sc_client .models import ScIdtfResolveParams ,ScAddr ,ScTemplate 
        from sc_client .constants import sc_types 

        question_addr =ScAddr (int (question_id ))
        result =test_agent_get_answers (question_addr )

        print (f"DEBUG test_get_answers result: {result }")

        if result ['status']=='valid':
            answers_list =[]


            nrel_content =client .resolve_keynodes (
            ScIdtfResolveParams (idtf ='nrel_content',type =sc_types .NODE_CONST_NOROLE )
            )[0 ]

            for answer_item in result .get ('answers',[]):
                answer_addr =answer_item ['answer_addr']


                answer_template =ScTemplate ()
                answer_template .quintuple (
                answer_addr ,
                sc_types .EDGE_D_COMMON_VAR ,
                sc_types .LINK_VAR >>"_answer_link",
                sc_types .EDGE_ACCESS_VAR_POS_PERM ,
                nrel_content 
                )

                answer_result =client .template_search (answer_template )

                answer_text =str (answer_addr .value )
                if answer_result and len (answer_result )>0 :
                    answer_link =answer_result [0 ].get ("_answer_link")
                    answer_content =client .get_link_content (answer_link )
                    if answer_content and len (answer_content )>0 :
                        answer_text =answer_content [0 ].data 

                answers_list .append ({
                "id":str (answer_addr .value ),
                "text":answer_text ,
                "addr":str (answer_addr .value )
                })

            return {
            "success":True ,
            "answers":answers_list 
            },200 
        else :
            return {"success":False ,"message":"Не удалось получить ответы"},404 
    except Exception as e :
        print (f"ERROR in test_get_answers: {e }")
        import traceback 
        traceback .print_exc ()
        return {"success":False ,"message":str (e )},500 


# две вкладки с реками и всеми темами
@main.route('/forum')
@login_required
def forum():
    """Форум: вкладки, семантический поиск и режим категорий"""
    try:
        from .agents.ostis import Ostis
        from config import Config

        username = get_user_login_from_current_user()
        active_tab = request.args.get("tab", "recommendations")
        mode = request.args.get("mode", "normal")
        search_query = request.args.get("q", "").strip()
        selected_tag = request.args.get("tag", "all")

        ostis_instance = Ostis(Config.OSTIS_URL)
        all_topics = load_all_topics_with_details(ostis_instance)

        if selected_tag != "all":
            filtered_topics = [
                topic for topic in all_topics
                if selected_tag in topic.get("tag_keys", [])
            ]
        else:
            filtered_topics = all_topics

        viewed_topic_ids = get_recent_viewed_topic_ids(username, limit=7)
        viewed_topics_map = {topic["addr"]: topic for topic in all_topics}
        viewed_topics = [
            viewed_topics_map[topic_id]
            for topic_id in viewed_topic_ids
            if topic_id in viewed_topics_map
        ]

        recommended_topics = build_personalized_recommendations(
            viewed_topics,
            all_topics,
            limit=10
        ) if viewed_topics else []

        if mode == "categories" and selected_tag != "all":
            recommended_topics = [
                topic for topic in recommended_topics
                if selected_tag in topic.get("tag_keys", [])
            ]

        search_results = search_topics_by_semantics(
            search_query,
            filtered_topics,
            limit=30
        ) if search_query else []

        return render_template(
            'forum.html',
            active_tab=active_tab,
            mode=mode,
            search_query=search_query,
            search_results=search_results,
            recommended_topics=recommended_topics,
            all_topics=filtered_topics,
            has_history=bool(viewed_topics),
            selected_tag=selected_tag,
            tag_options=TAG_OPTIONS
        )

    except Exception as e:
        flash(f'Ошибка загрузки форума: {str(e)}', 'error')
        return render_template(
            'forum.html',
            active_tab='all',
            mode='normal',
            search_query='',
            search_results=[],
            recommended_topics=[],
            all_topics=[],
            has_history=False,
            selected_tag='all',
            tag_options=TAG_OPTIONS
        )

@main .route ('/forum/create_topic')
@login_required 
def forum_create_topic ():
    """Страница создания нового топика"""
    return render_template ('forum_create_topic.html')


@main .route ('/forum/create_topic',methods =['POST'])
@login_required 
def forum_create_topic_post ():
    """Создание нового топика"""
    try :
        from .agents .ostis import Ostis ,result 
        from config import Config 

        title =request .form .get ('title')
        description =request .form .get ('description')

        if not title or not description :
            flash ('Заполните все поля','error')
            return redirect (url_for ('main.forum_create_topic'))


        username =get_user_login_from_current_user ()
        if not username :
            flash ('Пользователь не авторизован','error')
            return redirect (url_for ('main.auth'))

        ostis_instance =Ostis (Config .OSTIS_URL )
        response =ostis_instance .call_add_topic_agent (
        action_name ="action_add_topic",
        username =username ,
        title =title ,
        description =description 
        )

        if response and response .get ('message')==result .SUCCESS :
            flash ('Топик успешно создан!','success')
            return redirect (url_for ('main.forum'))
        else :
            flash ('Ошибка создания топика','error')
            return redirect (url_for ('main.forum_create_topic'))

    except Exception as e :
        flash (f'Ошибка: {str (e )}','error')
        return redirect (url_for ('main.forum_create_topic'))




@main.route('/forum/topic/<int:topic_addr>')
@login_required
def forum_topic(topic_addr):
    try:
        from .agents.ostis import Ostis
        from config import Config

        sort_type = request.args.get('sort_type', 'by_date')
        filter_author = request.args.get('filter_author', '')
        filter_best = request.args.get('filter_best', 'false')
        filter_experts = request.args.get('filter_experts', 'false')

        topic_sc_addr = ScAddr(topic_addr)
        ostis_instance = Ostis(Config.OSTIS_URL)

        topic_details = ostis_instance.get_topic_details(topic_sc_addr)
        messages = ostis_instance.get_topic_messages(topic_sc_addr)

        topic_tags = get_or_create_topic_tags(
            topic_addr=topic_addr,
            title=topic_details.get("title", ""),
            description=topic_details.get("description", "")

        )
        username = get_user_login_from_current_user()
        save_topic_view(username, topic_addr)
        from_rec = request.args.get("from_rec")
        feedback_saved = request.args.get("feedback_saved")

        # Применяем фильтры
        if filter_author:
            messages = [m for m in messages if filter_author.lower() in m.get('author', '').lower()]
        if filter_best == 'true':
            messages = [m for m in messages if m.get('likes', 0) > m.get('dislikes', 0)]
        if filter_experts == 'true':
            messages = [m for m in messages if m.get('is_expert')]

        # Определяем лучшее сообщение (до сортировки)
        best_message_addr = None
        if messages:
            best = max(messages, key=lambda m: m.get('likes', 0) - m.get('dislikes', 0))
            if best.get('likes', 0) > best.get('dislikes', 0):
                best_message_addr = best.get('addr')

        # Сортировка
        if sort_type == 'by_rating':
            messages = sorted(messages, key=lambda m: m.get('likes', 0) - m.get('dislikes', 0), reverse=True)
        else:
            messages = sorted(messages, key=lambda m: m.get('addr', 0))

        current_messages_text = " ".join(
            message.get("content", "")
            for message in messages[:3]
        )

        all_topics_raw = ostis_instance.get_all_topics()
        all_topics = []

        for topic in all_topics_raw:
            other_topic_addr = ScAddr(topic["addr"])
            details = ostis_instance.get_topic_details(other_topic_addr)
            topic_messages = ostis_instance.get_topic_messages(other_topic_addr)

            messages_text = " ".join(
                message.get("content", "")
                for message in topic_messages[:3]
            )

            all_topics.append({
                "addr": topic["addr"],
                "title": topic.get("title", ""),
                "description": details.get("description", ""),
                "messages_text": messages_text
            })

        current_topic_for_rec = {
            "addr": topic_addr,
            "title": topic_details.get("title", ""),
            "description": topic_details.get("description", ""),
            "messages_text": current_messages_text
        }

        recommendations = build_recommendations(
            current_topic_for_rec,
            all_topics,
            limit=5
        )
        user_votes = session.get('votes', {})

        return render_template(
            'forum_topic.html',
            topic=topic_details,
            messages=messages,
            topic_addr=topic_addr,
            user_votes=user_votes,
            recommendations=recommendations,
            from_rec=from_rec,
            topic_tags=topic_tags,
            feedback_saved=feedback_saved,
            current_sort=sort_type,
            filter_author=filter_author,
            filter_best=filter_best,
            filter_experts=filter_experts,
            best_message_addr=best_message_addr,
        )

    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return redirect(url_for('main.forum'))
    
#опрос реков
@main.route('/forum/recommendation_feedback', methods=['POST'])
@login_required
def recommendation_feedback():
    try:
        username = get_user_login_from_current_user()

        source_topic_addr = int(request.form.get("source_topic_addr"))
        recommended_topic_addr = int(request.form.get("recommended_topic_addr"))
        useful = request.form.get("useful")

        if useful not in ("yes", "no"):
            #flash("Некорректный ответ", "error")
            return redirect(url_for(
                'main.forum_topic',
                topic_addr=recommended_topic_addr,
                from_rec=source_topic_addr,
                feedback_saved='0'
            ))

        save_feedback(
            username=username,
            source_topic_addr=source_topic_addr,
            recommended_topic_addr=recommended_topic_addr,
            useful=useful
        )

        #flash(
        return redirect(url_for(
            'main.forum_topic',
            topic_addr=recommended_topic_addr,
            from_rec=source_topic_addr,
            feedback_saved= '1'
        ))

    except Exception as e:
        #flash
        return redirect(url_for('main.forum'))  
    



@main.route('/forum/topic/<int:topic_addr>/add_message', methods=['POST'])
@login_required
def forum_add_message(topic_addr):
    import base64
    try:
        from .agents.ostis import Ostis, result
        from config import Config
        from .utils.profanity_filter import censor_text

        message_text = request.form.get('message')
        if not message_text:
            flash('Сообщение не может быть пустым', 'error')
            return redirect(url_for('main.forum_topic', topic_addr=topic_addr))

        # Цензура
        censored_text, was_censored = censor_text(message_text)
        if was_censored:
            flash('Некоторые слова в вашем сообщении были заменены согласно правилам форума.', 'warning')

        username = get_user_login_from_current_user()
        if not username:
            flash('Ошибка авторизации', 'error')
            return redirect(url_for('main.auth'))

        # Фото
        image_base64 = None
        image_name = None
        image_mime = None
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename:
                image_name = file.filename
                image_mime = file.mimetype
                image_base64 = base64.b64encode(file.read()).decode('utf-8')

        topic_sc_addr = ScAddr(topic_addr)
        ostis_instance = Ostis(Config.OSTIS_URL)
        response = ostis_instance.call_add_message_agent(
            action_name='action_add_message',
            username=username,
            topic_addr=topic_sc_addr,
            message_text=censored_text,
            image_base64=image_base64,
            image_name=image_name,
            image_mime=image_mime
        )

        if response and response.get('message') == result.SUCCESS:
            flash('Сообщение добавлено!', 'success')
        else:
            flash('Ошибка при добавлении сообщения', 'error')

    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')

    return redirect(url_for('main.forum_topic', topic_addr=topic_addr))

@main.route('/forum/topic/<int:topic_addr>/message/<int:message_addr>/rate', methods=['POST'])
@login_required
def forum_rate_message(topic_addr, message_addr):
    try:
        from .agents.ostis import Ostis
        from config import Config

        rating_type = request.form.get('rating_type')
        print(f"DEBUG rate: topic={topic_addr}, message={message_addr}, type={rating_type}")

        # Инициализируем хранилище голосов в сессии
        if 'votes' not in session:
            session['votes'] = {}

        vote_key = str(message_addr)

        # Проверяем — уже голосовал
        if vote_key in session['votes']:
            return {'status': 'already_voted', 'voted': session['votes'][vote_key]}, 200

        ostis_instance = Ostis(Config.OSTIS_URL)
        response = ostis_instance.call_rate_message_agent(
            action_name='action_rate_message',
            message_addr=ScAddr(message_addr),
            rating_type=rating_type
        )

        if response:
            session['votes'][vote_key] = rating_type
            session.modified = True
            return {'status': 'ok'}, 200
        else:
            return {'status': 'error'}, 500

    except Exception as e:
        print(f"ERROR in forum_rate_message: {e}")
        import traceback
        traceback.print_exc()
        return {'status': 'error', 'message': str(e)}, 500

@main.route('/cabinet')
@login_required
def cabinet():
    return render_template('cabinet.html', user=current_user)

@main.route('/api/forum/delete_message', methods=['POST'])
@login_required
def delete_message():
    try:
        data = request.get_json()
        message_addr = data.get('message_addr')

        if not message_addr:
            return {'success': False, 'message': 'Не указан message_addr'}, 400

        from .agents.ostis import Ostis
        from config import Config

        ostis_instance = Ostis(Config.OSTIS_URL)
        response = ostis_instance.call_delete_message_agent(
            action_name="action_delete_message",
            message_addr=ScAddr(int(message_addr))
        )

        if response and response.get('message') == result.SUCCESS:
            return {'success': True}, 200
        return {'success': False, 'message': 'Агент вернул FAILURE'}, 500

    except Exception as e:
        print(f"ERROR delete_message: {e}")
        import traceback
        traceback.print_exc()
        return {'success': False, 'message': str(e)}, 500

@main.route('/api/forum/search', methods=['GET'])
@login_required
def api_forum_search():
    query = request.args.get('q', '').strip().lower()
    if not query:
        return {'results': []}

    try:
        from .agents.ostis import Ostis
        from config import Config
        ostis_instance = Ostis(Config.OSTIS_URL)
        all_topics = ostis_instance.get_all_topics()
        results = [
            t for t in all_topics
            if query in (t.get('title') or '').lower()
        ]
        return {'results': results}
    except Exception as e:
        return {'error': str(e), 'results': []}, 500

@main.route('/api/forum/edit_message', methods=['POST'])
@login_required
def edit_message():
    try:
        data = request.get_json()
        message_addr = data.get('message_addr')
        new_text = data.get('new_text', '').strip()

        if not message_addr or not new_text:
            return {'success': False, 'message': 'Не указан message_addr или текст'}, 400

        from .agents.ostis import Ostis
        from config import Config

        ostis_instance = Ostis(Config.OSTIS_URL)
        response = ostis_instance.call_edit_message_agent(
            action_name="action_edit_message",
            message_addr=ScAddr(int(message_addr)),
            new_text=new_text
        )

        if response and response.get('message') == result.SUCCESS:
            return {'success': True}, 200
        return {'success': False, 'message': 'Агент вернул FAILURE'}, 500

    except Exception as e:
        print(f"ERROR edit_message: {e}")
        import traceback
        traceback.print_exc()
        return {'success': False, 'message': str(e)}, 500


# ============================================================================
# CABINET API ENDPOINTS
# ============================================================================

@main.route('/api/profile', methods=['GET'])
@login_required
def api_get_profile():
    user_email = get_user_login_from_current_user()
    profile_result = get_user_profile(user_email)
    return jsonify(profile_result)


@main.route('/api/profile', methods=['PUT'])
@login_required
def api_update_profile():
    user_email = get_user_login_from_current_user()
    data = request.get_json()
    profile_result = update_user_profile(user_email, data)
    return jsonify(profile_result)


@main.route('/api/settings', methods=['GET'])
@login_required
def api_get_settings():
    user_email = get_user_login_from_current_user()
    settings_result = get_user_settings(user_email)
    return jsonify(settings_result)


@main.route('/api/settings', methods=['PUT'])
@login_required
def api_update_settings():
    user_email = get_user_login_from_current_user()
    settings = request.get_json()
    settings_result = update_user_settings(user_email, settings)
    return jsonify(settings_result)


@main.route('/api/history', methods=['GET'])
@login_required
def api_get_history():
    user_email = get_user_login_from_current_user()
    period = request.args.get('period', 'week')
    history_result = get_user_history(user_email, period)
    return jsonify(history_result)


@main.route('/api/history', methods=['DELETE'])
@login_required
def api_clear_history():
    user_email = get_user_login_from_current_user()
    history_result = clear_user_history(user_email)
    return jsonify(history_result)


@main.route('/api/bookmarks', methods=['GET'])
@login_required
def api_get_bookmarks():
    user_email = get_user_login_from_current_user()
    bookmarks_result = get_user_bookmarks(user_email)
    return jsonify(bookmarks_result)


@main.route('/api/bookmarks', methods=['POST'])
@login_required
def api_add_bookmark():
    user_email = get_user_login_from_current_user()
    data = request.get_json()
    bookmarks_result = add_user_bookmark(
        user_email,
        data.get('article_id'),
        data.get('title'),
        data.get('tags', [])
    )
    return jsonify(bookmarks_result)


@main.route('/api/bookmarks', methods=['DELETE'])
@login_required
def api_delete_bookmark():
    user_email = get_user_login_from_current_user()
    bookmark_id = request.args.get('id')
    bookmarks_result = delete_user_bookmark(user_email, bookmark_id)
    return jsonify(bookmarks_result)


@main.route('/api/notes', methods=['GET'])
@login_required
def api_get_notes():
    user_email = get_user_login_from_current_user()
    notes_result = get_user_notes(user_email)
    return jsonify(notes_result)


@main.route('/api/notes', methods=['POST'])
@login_required
def api_add_note():
    user_email = get_user_login_from_current_user()
    data = request.get_json()
    notes_result = add_user_note(
        user_email,
        data.get('article_id'),
        data.get('article_title'),
        data.get('text')
    )
    return jsonify(notes_result)


@main.route('/api/notes', methods=['PUT'])
@login_required
def api_update_note():
    user_email = get_user_login_from_current_user()
    data = request.get_json()
    notes_result = update_user_note(user_email, data.get('id'), data.get('text'))
    return jsonify(notes_result)


@main.route('/api/notes', methods=['DELETE'])
@login_required
def api_delete_note():
    user_email = get_user_login_from_current_user()
    note_id = request.args.get('id')
    notes_result = delete_user_note(user_email, note_id)
    return jsonify(notes_result)


@main.route('/api/articles/search', methods=['GET'])
def api_search_articles():
    query = request.args.get('q', '')
    if len(query) < 2:
        return jsonify({'results': []})

    matches = search_articles(query, limit=10)
    articles = [
        {
            'title': item['title'],
            'content': item['content'][:100] + '...' if len(item['content']) > 100 else item['content'],
            'url': url_for('main.article_view', article_id=item['id']),
        }
        for item in matches
    ]
    return jsonify({'results': articles})


@main.route("/documents", methods=["GET", "POST"])
@main.route("/documents/<template_slug>", methods=["GET", "POST"])
def documents(template_slug="consumer-claim"):
    """Генерация юридического документа по данным формы"""
    doc = DOCUMENT_FORMS.get(template_slug)
    if doc is None:
        abort(404)
    values = {f["key"]: "" for f in doc["fields"]}
    model = current_app.config.get("DOCUMENT_OLLAMA_MODEL")
    if "penalty_requested" in values and not model:
        values["penalty_requested"] = "no"
    missing, invalid = [], {}
    preview = error = notice = None
    description = ""

    if request.method == "POST":
        action = request.form.get("action", "preview")
        for f in doc["fields"]:
            key = f["key"]
            values[key], problem = field_value(f, request.form.get(key, values[key]))
            if problem:
                invalid[key] = problem

        if action == "extract":
            description = request.form.get("description", "").strip()
            if not model:
                error = "Извлечение из описания отключено. Заполните форму вручную."
            elif not description or len(description) > DESCRIPTION_LIMIT:
                error = f"Введите описание длиной от 1 до {DESCRIPTION_LIMIT} символов."
            else:
                cleaned = " ".join("".join(c if c.isprintable() else " " for c in description).split())
                try:
                    suggestions = extract_fields(doc, cleaned, model)
                except ExtractionError:
                    error = "Локальная модель недоступна. Заполните форму вручную."
                else:
                    filled = [key for key in suggestions if not values[key]]
                    for key in filled:
                        values[key] = suggestions[key]
                    notice = ("Проверьте заполненные поля и нажмите «Сформировать»."
                              if filled else "Новые данные не найдены. Заполните форму вручную.")
        elif action in ("preview", "download"):
            if "date_order" in doc:
                start, end, message = doc["date_order"]
                if values[start] and values[end] and start not in invalid and end not in invalid:
                    if values[end] < values[start]:
                        invalid[end] = message
        else:
            error = "Выберите действие в форме."

        if action in ("preview", "download") and not invalid:
            try:
                missing = check_document(doc["idtf"], values)
                if not missing:
                    preview = generate_document(doc["idtf"], values_for_document(doc, values))
                    if not preview:
                        error = "Не удалось сформировать документ по этому шаблону."
                if action == "download" and preview:
                    response = send_file(
                        build_docx(
                            preview, has_addressee=doc.get("has_addressee", True),
                            section_headings=doc.get("section_headings", ()),
                        ),
                        as_attachment=True, download_name=doc["filename"],
                        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                    response.headers["Cache-Control"] = "no-store"
                    return response
            except Exception as exc:
                current_app.logger.warning("Ошибка генератора документов: %s", type(exc).__name__)
                error = "Ошибка при обращении к системе. Попробуйте позже."

    response = make_response(render_template(
        "documents.html", doc=doc, values=values, missing=missing, invalid=invalid,
        preview=preview, error=error, notice=notice, model_enabled=bool(model),
        description=description, description_limit=DESCRIPTION_LIMIT, field_limit=FIELD_LIMIT,
    ))
    response.headers["Cache-Control"] = "no-store"
    return response
