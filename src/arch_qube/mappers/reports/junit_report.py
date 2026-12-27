"""ReportDto -> JUnit XML (Jenkins): each rule is a test case."""
from __future__ import annotations
from xml.dom.minidom import parseString
from xml.etree.ElementTree import Element, SubElement, tostring

from arch_qube.dto.report_dto import ReportDto
from arch_qube.mappers.reports.unjudged import why_not_judged


def render_junit(report: ReportDto) -> str:
    suite = Element("testsuite", {
        "name": f"arch-qube-{report.framework}",
        "tests": str(len(report.rules)),
        "failures": str(sum(1 for r in report.evaluated if not r.passed)),
        "errors": "0",
        "skipped": str(len(report.not_evaluated) + len(report.not_applicable)),
    })

    for r in report.rules:
        tc = SubElement(suite, "testcase", {
            "name": r.rule_name,
            "classname": f"arch-qube.{r.category}.{r.rule_id}",
        })
        if not r.evaluated:
            SubElement(tc, "skipped", {"message": why_not_judged(r)})
        elif not r.passed:
            msg_lines = [f"{v.file}:{v.line} — {v.message}" for v in r.violations]
            failure = SubElement(tc, "failure", {
                "message": f"{r.rule_name}: {len(r.violations)} violation(s)",
                "type": r.severity,
            })
            failure.text = "\n".join(msg_lines)

    raw = tostring(suite, encoding="unicode")
    return parseString(raw).toprettyxml(indent="  ")
