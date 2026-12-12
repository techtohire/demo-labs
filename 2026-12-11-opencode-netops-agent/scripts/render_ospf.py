from jinja2 import Template

tpl = Template(open("templates/ospf_router.j2").read())
print(
    tpl.render(
        ospf_pid=1,
        router_id="192.0.2.11",
        app_network="198.51.100.128",
        subinterface="GigabitEthernet0/2.250",
    )
)
