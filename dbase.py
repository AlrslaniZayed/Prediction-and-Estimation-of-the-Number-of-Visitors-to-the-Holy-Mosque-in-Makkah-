import mysql.connector
from mysql.connector import Error

class db:
    def connect():
        try:
            connection = mysql.connector.connect(host='localhost',
                                                 database='db_crowd',
                                                 user='root',
                                                 password='', charset = 'utf8', use_unicode=True)
            if connection.is_connected():
                return connection
    
        except Error as e:
            print("Error while connecting to MySQL", e)
    
    def selectQry(con, qry):
        db.connect()
        sql_select_Query = qry
        cursor = con.cursor(dictionary=True)
        cursor.execute(sql_select_Query)
        # get all records
        records = cursor.fetchall()
        return records
    
    # insert, update, delete
    def crudQry(con, qry):
        sql_Query = qry
        cursor = con.cursor(dictionary=True)
        cursor.execute(sql_Query)
        inserted_id = cursor.lastrowid
        return inserted_id

    def closeCon(con):
        if con.is_connected():
            cursor = con.cursor()
            cursor.close()
            con.close()        

