"""SOAP 1.1 messages for the core's published contract.

There is no WSDL, and the page that describes the contract leaves some details of the replies open
(the case of element names, the shape of a fault). So we send exactly what it says, and read
liberally: values are found by element name, whatever the namespace, nesting or case, and a fault
by the contract's code anywhere inside it.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from xml.etree import ElementTree

SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
CORE = "http://starrhealth.example/core/v1"

SESSION_EXPIRED = "SESSION_EXPIRED"
SYSTEM_BUSY = "SYSTEM_BUSY"
POLICY_NOT_FOUND = "POLICY_NOT_FOUND"
INVALID_REQUEST = "INVALID_REQUEST"
FAULTS = (SESSION_EXPIRED, SYSTEM_BUSY, POLICY_NOT_FOUND, INVALID_REQUEST)

# XML 1.0 has no way to write these, so one in a remark would make the whole message unreadable.
_NOT_XML = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


class SoapFaultError(Exception):
    """The core answered with a fault. `code` is one of FAULTS, or empty for one not published."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(f"{code or 'fault'}: {text}")
        self.code = code


class UnreadableReplyError(Exception):
    """Not a SOAP envelope: a gateway's error page, or a body cut short."""


@dataclass(frozen=True)
class Reply:
    values: Mapping[str, str]  # by lower-case element name

    def get(self, name: str) -> str | None:
        return self.values.get(name.casefold()) or None


def soap_action(operation: str) -> str:
    return f'"{CORE}/{operation}"'  # SOAP 1.1: a quoted URI


def write(operation: str, fields: Mapping[str, str]) -> bytes:
    call = ElementTree.Element(f"{{{CORE}}}{operation}")
    for name, value in fields.items():
        ElementTree.SubElement(call, f"{{{CORE}}}{name}").text = _NOT_XML.sub(" ", value)
    body = ElementTree.tostring(call, encoding="unicode", default_namespace=CORE)
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        f'<soap:Envelope xmlns:soap="{SOAP}"><soap:Body>{body}</soap:Body></soap:Envelope>'
    ).encode()


def read(content: bytes) -> Reply:
    if b"<!DOCTYPE" in content:  # SOAP forbids one, and entity attacks need one
        raise UnreadableReplyError("the reply has a document type declaration")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError:
        raise UnreadableReplyError("the reply is not XML") from None
    if _name(root) != "envelope":
        raise UnreadableReplyError("the reply is not a SOAP envelope")
    fault = next((element for element in root.iter() if _name(element) == "fault"), None)
    if fault is not None:
        raise _fault(fault)
    leaves = (element for element in root.iter() if len(element) == 0)
    return Reply({_name(element): (element.text or "").strip() for element in leaves})


def _fault(fault: ElementTree.Element) -> SoapFaultError:
    texts = [text.strip() for text in fault.itertext() if text.strip()]
    code = next((code for code in FAULTS if any(code in text for text in texts)), "")
    if not code and texts and texts[0].rpartition(":")[2].casefold() == "client":
        code = INVALID_REQUEST  # SOAP 1.1: a Client fault must not be sent again unchanged
    return SoapFaultError(code, " | ".join(texts)[:200])


def _name(element: ElementTree.Element) -> str:
    return element.tag.rpartition("}")[2].casefold()
