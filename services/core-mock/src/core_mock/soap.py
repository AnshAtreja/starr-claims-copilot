"""SOAP 1.1 as the contract describes it: read a call strictly, write a reply or a fault."""

from collections.abc import Mapping
from xml.etree import ElementTree

from core_mock.system import CoreFaultError

SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
CORE = "http://starrhealth.example/core/v1"

ElementTree.register_namespace("soapenv", SOAP)
ElementTree.register_namespace("core", CORE)


def read_call(content: bytes, soap_action: str | None) -> tuple[str, dict[str, str]]:
    """The operation and its values. Anything the contract does not allow is an INVALID_REQUEST:
    a wrong namespace, a missing SOAPAction, or one that names another operation."""
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise CoreFaultError("INVALID_REQUEST", "not well-formed XML") from exc
    body = root.find(f"{{{SOAP}}}Body")
    if root.tag != f"{{{SOAP}}}Envelope" or body is None or len(body) != 1:
        raise CoreFaultError("INVALID_REQUEST", "not a SOAP 1.1 envelope with one call")
    call = body[0]
    operation = call.tag.removeprefix(f"{{{CORE}}}")
    if operation == call.tag or not all(e.tag.startswith(f"{{{CORE}}}") for e in call):
        raise CoreFaultError("INVALID_REQUEST", "an element outside the core namespace")
    if soap_action is None or soap_action.strip('"').rpartition("/")[2] != operation:
        raise CoreFaultError("INVALID_REQUEST", "SOAPAction does not name the operation")
    return operation, {e.tag.removeprefix(f"{{{CORE}}}"): e.text or "" for e in call}


def write_reply(operation: str, values: Mapping[str, str]) -> bytes:
    envelope, body = _envelope()
    reply = ElementTree.SubElement(body, f"{{{CORE}}}{operation}Response")
    if operation == "GetPolicy":  # the contract nests this one: GetPolicy(...) -> Policy (...)
        reply = ElementTree.SubElement(reply, f"{{{CORE}}}Policy")
    for name, value in values.items():
        ElementTree.SubElement(reply, f"{{{CORE}}}{name}").text = value
    return _write(envelope)


def write_fault(fault: CoreFaultError) -> bytes:
    envelope, body = _envelope()
    element = ElementTree.SubElement(body, f"{{{SOAP}}}Fault")
    side = "Client" if fault.code in ("INVALID_REQUEST", "POLICY_NOT_FOUND") else "Server"
    ElementTree.SubElement(element, "faultcode").text = f"soapenv:{side}"
    ElementTree.SubElement(element, "faultstring").text = fault.text
    detail = ElementTree.SubElement(element, "detail")
    ElementTree.SubElement(detail, f"{{{CORE}}}ErrorCode").text = fault.code
    return _write(envelope)


def _envelope() -> tuple[ElementTree.Element, ElementTree.Element]:
    envelope = ElementTree.Element(f"{{{SOAP}}}Envelope")
    return envelope, ElementTree.SubElement(envelope, f"{{{SOAP}}}Body")


def _write(envelope: ElementTree.Element) -> bytes:
    content: bytes = ElementTree.tostring(envelope, encoding="utf-8", xml_declaration=True)
    return content
