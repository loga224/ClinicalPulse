# Standards references

- [HL7 FHIR R4 RESTful API](https://hl7.org/fhir/R4/http.html) defines the read, search, create, update and transaction interactions represented as monitoring metadata.
- [HL7 FHIR R4 OperationOutcome](https://hl7.org/fhir/R4/operationoutcome.html) describes diagnostics. ClinicalPulse stores a bounded issue classification and discards payload text.
- [HL7 FHIR R4 CapabilityStatement](https://hl7.org/fhir/R4/capabilitystatement.html) is the connector's version and type check for FHIR discovery.
- [HL7 v2 implementation resources](https://www.hl7.org/implement/standards/product_brief.cfm?product_id=185) cover HL7 v2. The probe uses MLLP-framed synthetic ADT A08 and validates ACK codes against the control ID.
- [DICOM Part 7](https://dicom.nema.org/medical/dicom/current/output/html/part07.html) defines message exchange and C-ECHO.
