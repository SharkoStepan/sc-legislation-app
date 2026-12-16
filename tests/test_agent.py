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


def test_dictionary_agent(client):
    with client.session_transaction() as session:
        session["_user_id"] = "123"
        session["_fresh"] = True

    term = "Договор"
    with patch("service.views.get_term_titles", return_value=[term]), \
            patch("service.views.directory_agent", return_value={"message": ["Договор найма"]}) as search:
        response = client.post("/directory", data={"directory_entry": term})

    search.assert_called_once_with(content=term)
    assert response.status_code == 302
    assert response.location == "/directory_results"
    result = client.get(response.location)
    assert result.status_code == 200
    assert "<h3>Договор найма</h3>" in result.get_data(as_text=True)


def test_dictionary_redirects_anonymous_user(client):
    response = client.post("/directory", data={"directory_entry": "Договор"}, follow_redirects=True)
    assert response.request.path == "/auth"
    assert response.status_code == 200
    assert "<h2>Вход в систему</h2>" in response.get_data(as_text=True)
