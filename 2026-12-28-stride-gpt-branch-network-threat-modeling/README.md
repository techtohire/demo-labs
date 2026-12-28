# Review a branch office with STRIDE GPT

This exercise uses the [STRIDE GPT web app](https://github.com/mrwadams/stride-gpt) and its published 0.21.0 image. The office in branch.txt is a design to review. No branch devices are deployed. Use made-up data only. A local web page can still send your text to another computer.

## Prepare

Use a Linux shell with Docker and Docker Compose. The recording uses Ubuntu 24.04 inside Windows Subsystem for Linux. Use a trusted model service that understands OpenAI requests on port 11437. This example expects qwen4-uncensored:latest. The provider adds /v1 itself. Use an isolated lab link because this example uses an unencrypted connection. Check that local port 23501 and the project and network names are free.

Open this folder. Set MODEL_IP to the numeric address of your model service in the current shell. Replace this example documentation address before running it.

    export MODEL_IP=192.0.2.20

Read compose.yaml. It gives the service address the name model inside the container. It also mounts light.toml so the page uses light colors. Keep your own address out of files you share.

Check each command before running the next.

    docker --version

    docker compose -p stride-gpt-demo version

    docker compose -p stride-gpt-demo config --services

Expect review. Download the packaged app.

    docker compose -p stride-gpt-demo pull --quiet

Start it in the background.

    docker compose -p stride-gpt-demo up -d

Check where the page is available.

    docker compose -p stride-gpt-demo port review 8501

Check whether the service lists the requested model.

    docker compose -p stride-gpt-demo exec -T review python < check.py

True means the name was listed. A small test request to the service should also return words before you start a review.

## Request settings for this model

The unmodified image returned a format error and then an unusable one-row table during our test. To reproduce the adjusted request, read request.py first. This small change targets the installed 0.21.0 image. It changes the copy inside this disposable container. Apply it only once to a fresh container.

    docker compose -p stride-gpt-demo exec -T review python < request.py

    docker compose -p stride-gpt-demo restart review

The script looks for the first model call in the installed Python file. For LM Studio Server it raises the reply limit to 12000 pieces of text and asks the server to turn off thinking. A server can ignore that option. For prompts containing improvement_suggestions it also requests a single structured object. It does not write any answer. Removing the container removes this change. Reload the browser and enter the settings again.

## Review

Open http://127.0.0.1:23501 in a browser. Choose LM Studio Server. The address should be http://model:11437. If the client reports missing credentials, use the placeholder your local provider accepts in the masked key field. Keep real keys private. Verify the model name before continuing.

Paste branch.txt into the description. Choose Web application and Confidential. Select Yes for internet access because the public form is in scope. Select MFA, meaning more than one kind of proof at sign-in. The visitor form does not give anyone staff rights.

Click Generate Threat Model once. Allow several minutes for a cold start. If the list is empty, check the provider, model name and service status. Save the text before reloading. Do not treat an empty list as a clean bill of health.

Review each row. Who can reach the target? What permission would be needed? What could be lost? Compare any technique numbers with [MITRE ATT&CK](https://attack.mitre.org/). Use Download Threat Model to save the table and questions. The other tabs have separate exports. Keep downloaded files private.

Use Attack Tree to review possible paths and Mitigations to request safeguards. Mark assumptions and blocked routes. Choose an owner and a check for each accepted fix. Repeat after changes.

## Remove the lab

From the same folder and shell run

    docker compose -p stride-gpt-demo down -v

Remove the image only if this lab added it and nobody else uses it.

    docker image rm mrwadams/stridegpt:0.21.0

## Checks from the recording

Our run returned 25 threats across the six kinds. The separate list of safeguards ended during row 20. We kept that file as a partial draft. The last service interruption case and four cases about gaining extra rights had no separate matching rows. Your wording and counts may differ.

Compare the office-to-settings claim with the dedicated desk rule. Ask who can start the connection. Ask whether the app checks the role as well. Confirm how the form identifies itself and whether it can ever change a saved order. Protect the seven-day record independently and agree on how to spot missing entries.

Check the suggested numbers against the catalog. [Local Accounts](https://attack.mitre.org/techniques/T1078/003/) requires evidence about where accounts are managed. [Network Service Discovery](https://attack.mitre.org/techniques/T1046/) does not establish permission to read settings. [Application Exhaustion Flood](https://attack.mitre.org/techniques/T1499/003/) describes repeated work that uses up the app's resources. An oversized order alone is insufficient evidence.
