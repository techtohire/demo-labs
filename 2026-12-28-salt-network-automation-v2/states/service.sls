service_route:
  cmd.run:
    - name: ip route replace 192.0.2.9/32 via 10.203.72.3 dev lan1
    - unless: ip route show exact 192.0.2.9/32 via 10.203.72.3 dev lan1 | grep -q .
