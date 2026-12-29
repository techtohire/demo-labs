from trace import *
a=list(packets('client.pcap'))
x=a[-1][1]
mac=a[-1][5][28:34]
print('Transaction',x,'  client',mac.hex(':'))
for file in ['client.pcap','server.pcap']:
 m=[r[2] for r in packets(file) if r[1]==x and r[5][28:34]==mac]
 print(file,len(m),' / '.join(m))
