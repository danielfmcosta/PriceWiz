import os
import sys
import socket
import selectors
import json

from bootstrap import setup

setup()

from pricewiz.transport.socket_server import start_socket

if __name__ == "__main__":
    start_socket()