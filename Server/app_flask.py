from flask import Flask, render_template
from scraper import export
from apscheduler.schedulers.background import BackgroundScheduler
import atexit
import logging

# Configurar logging
logging.basicConfig(level=logging.INFO)

app = Flask(__name__)

def scheduled_task():
    export()

scheduler = BackgroundScheduler()
scheduler.add_job(func=scheduled_task, trigger='cron', hour=15, minute=28)
scheduler.start()
logging.info("Programador iniciado")

# Apagar el programador cuando se cierre la aplicación
atexit.register(lambda: scheduler.shutdown())

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/about')
def about():
    return render_template('about.html')

if __name__ == '__main__':
    logging.info("Iniciando la aplicación Flask")
    app.run(host='0.0.0.0', port=5000)