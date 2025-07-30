from flask import Flask, render_template
from backend.models import db

app = None 

def setup_app():
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"]="sqlite:///vehicle_parking.sqlite3"
    app.config["SECRET_KEY"]  = "girishm018"
    #sqlite connection is missing
    db.init_app(app)
    app.app_context().push() #Direct access to other modules
    print("vehicle App is started")


setup_app()

from backend.controllers import *


if __name__ == "__main__":
    app.run(debug=True) 