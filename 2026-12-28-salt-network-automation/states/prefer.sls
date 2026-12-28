prefer_main:
  cmd.run:
    - name: ip route add 192.0.2.80/32 via 10.193.12.10 metric 10
    - unless: ip route show 192.0.2.80/32 | grep -Fq 'via 10.193.12.10 dev main0 metric 10'
