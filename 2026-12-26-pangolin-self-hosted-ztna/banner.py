import socket
with socket.create_server(("0.0.0.0", 22)) as server:
    while True:
        client, _ = server.accept()
        with client:
            client.sendall(b"SSH-2.0-PrivateSite_Lab\r\n")
