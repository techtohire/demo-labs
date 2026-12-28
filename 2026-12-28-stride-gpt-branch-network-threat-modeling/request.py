from pathlib import Path
file = Path("stride_gpt/core/llm.py")
source = file.read_text()
line = "    response = _completion(messages=messages, **kwargs)"
assert line in source
settings = """
    if config.provider == "LM Studio Server":
        kwargs["max_tokens"] = 12000
        kwargs["extra_body"] = {"think": False}
        if "improvement_suggestions" in str(messages):
            kwargs["response_format"] = {"type": "json_object"}
"""
file.write_text(source.replace(line, settings + line, 1))
print("Local model request settings saved")
