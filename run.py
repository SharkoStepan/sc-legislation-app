import os

from sc_kpm import ScServer 
from config import Config 
from service import create_app 

if __name__ =="__main__":
    app =create_app ()

    try :
        port = os.environ.get("SC_SERVER_PORT", Config.PORT_DEFAULT)
        server = ScServer(f"{Config.PROTOCOL_DEFAULT}://{Config.HOST_DEFAULT}:{port}")
        with server .connect ():
            app.run(
                debug=os.environ.get("FLASK_DEBUG") == "1",
                host=os.environ.get("FLASK_RUN_HOST", "127.0.0.1"),
                port=int(os.environ.get("FLASK_RUN_PORT", "5000")),
            )
    except Exception as e :
        from service .exceptions import ScServerError 
        raise ScServerError 