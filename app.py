"""Railpack/WSGI entry point - imports the Flask app from run.py"""
from run import app

if __name__ == "__main__":
    app.run()