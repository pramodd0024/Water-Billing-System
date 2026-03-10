# db.py
import mysql.connector

def get_connection():
    connection = mysql.connector.connect(
        host="localhost",
        user="root",
        password="root",  # तुमचा password असल्यास इथे द्या
        database="waterbill",
        autocommit=True
    )
    return connection
