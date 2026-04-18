import os


def get_socket_path():
    base = os.path.expanduser("~/.pricewiz")
    return os.path.join(base, "socket.sock")