"""External compatibility shim (agent code UNMODIFIED).

iac-scanner's analysis step calls `llm.with_structured_output(FindingsList)` where
FindingsList is a pydantic RootModel wrapping a top-level JSON *array*. OpenAI's
structured-output / function-calling API requires the root schema to be an *object*.
This shim transparently wraps any RootModel schema in a one-field object
({"root": [...]}) for the OpenAI call, then unwraps the result back into the original
RootModel. This is the standard OpenAI "wrap arrays in an object" pattern; iac-scanner
is not patched. Import this module before running iac-scan.
"""
from langchain_openai import ChatOpenAI
from langchain_core.runnables import RunnableLambda
from pydantic import RootModel, create_model

_orig = ChatOpenAI.with_structured_output

def _patched(self, schema=None, **kw):
    try:
        is_root = isinstance(schema, type) and issubclass(schema, RootModel)
    except TypeError:
        is_root = False
    if not is_root:
        return _orig(self, schema, **kw)
    ann = schema.model_fields["root"].annotation
    Wrapper = create_model("StructuredWrapper", root=(ann, ...))
    base = _orig(self, Wrapper, **kw)
    return base | RunnableLambda(lambda w: schema(root=w.root))

ChatOpenAI.with_structured_output = _patched
