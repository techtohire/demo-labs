@echo off
wsl.exe -d Ubuntu-24.04 -- docker exec netconf-demo-router %*
