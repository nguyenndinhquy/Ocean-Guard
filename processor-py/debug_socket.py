import socket
import sys

print(f"Python Executable: {sys.executable}")
print(f"Socket Module Location: {socket.__file__}")
try:
    print(f"socket.AF_INET: {socket.AF_INET}")
except AttributeError:
    print("ERROR: socket.AF_INET missing!")
    print("Dir(socket):", dir(socket))
