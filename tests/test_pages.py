from unittest.mock import patch

import flask_login 
import pytest 
from service import create_app 


class DummyUser (flask_login .UserMixin ):
    def __init__ (self ,id ="dummy"):
        self.id = id
        self.username = "test-user"


@pytest .fixture ()
def app ():
    app =create_app ("config.TestingConfig")

    login_manager =flask_login .LoginManager ()
    login_manager .init_app (app )

    @login_manager .user_loader 
    def load_user (user_id ):
        return DummyUser (id =user_id )

    ctx =app .app_context ()
    ctx .push ()

    yield app 

    ctx .pop ()


@pytest .fixture ()
def client (app ):
    return app .test_client ()


@pytest .fixture ()
def runner (app ):
    return app .test_cli_runner ()



def test_auth_page (client ):
    response =client .get ("/auth")
    assert response .status_code ==200 
    assert "<h2>Вход в систему</h2>" in response.get_data(as_text=True)


def test_reg_page (client ):
    response =client .get ("/reg")
    assert response .status_code ==200 
    assert "<h2>Регистрация</h2>"in response .get_data (as_text =True )


def test_directory_page_with_unauthorized_user (client ):
    response =client .get ("/directory")


    assert response.status_code == 302
    assert response.location == "/auth"


def test_requests_page_with_unauthorized_user (client ):
    response =client .get ("/requests")


    assert response.status_code == 302
    assert response.location == "/auth"


def test_show_calendar_page_with_unauthorized_user (client ):
    response =client .get ("/show_calendar")


    assert response.status_code == 302
    assert response.location == "/auth"


def test_templates_page_with_unauthorized_user (client ):
    response =client .get ("/templates")


    assert response.status_code == 302
    assert response.location == "/auth"



def test_directory_page_with_authorized_user (client ):
    with client .session_transaction ()as session :
        session ["_user_id"]="123"
    with patch("service.views.get_term_titles", return_value=[]) as titles:
        response = client.get("/directory")
    titles.assert_called_once_with()
    assert response.status_code == 200
    assert "<h1>Справочник терминов</h1>" in response.get_data(as_text=True)


def test_requests_page_with_authorized_user (client ):
    with client .session_transaction ()as session :
        session ["_user_id"]="123"
    response =client .get ("/requests")
    assert response .status_code ==200 
    assert "<h1>Запросы</h1>" in response.get_data(as_text=True)


def test_show_calendar_page_with_authorized_user (client ):
    with client .session_transaction ()as session :
        session ["_user_id"]="123"
    response =client .get ("/show_calendar")
    assert 'События на выбранную дату' in " ".join(response.get_data(as_text=True).split())
    assert response .status_code ==200 


def test_templates_page_with_authorized_user (client ):
    with client .session_transaction ()as session :
        session ["_user_id"]="123"
    response =client .get ("/templates")
    assert response .status_code ==200 
    html = response.get_data(as_text=True)
    assert "<h1>Договоры</h1>" in html
    assert "Чат по подбору документа" in html
    assert "Выбрать самостоятельно" in html
