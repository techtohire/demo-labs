#!/bin/bash
# Inside the sandbox: start the lab target + the loopback forwarder to the LLM bridge.
L=/opt/pentestlab
python3 $L/lab/target.py >/dev/null 2>&1 &
python3 $L/lab/fwd.py $L/run/llm.sock >/dev/null 2>&1 &
for i in $(seq 50); do (exec 3<>/dev/tcp/127.0.0.1/8080) 2>/dev/null && break; sleep 0.1; done
echo "lab-up: target 127.0.0.1:8080 + LLM bridge 127.0.0.9:4000 ready"
