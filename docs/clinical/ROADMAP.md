# Neurosonic Clinical & Research

The shell includes a browser-local EDF/EDF+ check for header and record structure. Every PASS, FAIL, or ERROR result produces a reference PDF and JSON report with a unique reference ID, SHA-256 digest, technical findings, and UTC timestamps. The source file, report, and download URL remain in browser memory for 10 minutes, then expire; neither the file nor its metadata is sent to the backend. A PDF downloaded before expiry remains on the user's device.

| Stage | Workflow | Acceptance evidence |
| --- | --- | --- |
| EEG intake | Inspect a de-identified EDF/EDF+ export and download the temporary PDF reference protocol. | Valid EDF+C and EDF+D fixtures pass. Missing annotation channels and truncated records fail with a structured error and PDF report. Reports exclude identifiers, filenames and waveform data, and expire after 10 minutes. |
| AGI Sheet + Excel Core | Import versioned technical reports into the existing AGI Sheet model. Use Excel Core for formulas and XLSX export. Track fields for dataset reference, technical checks, analysis run and reviewer. | A de-identified report opens in the worksheet. Formula values match known inputs, and exported XLSX preserves formulas and provenance references. Service failures surface in the workspace. |
| NanoCube + MegaLayer | Bind approved dataset references and run configuration in HVOWM NanoCube. Execute versioned research analytics in MegaLayer. Return input and output digests, code and configuration versions, and measured timing to the sheet. | A fixed de-identified dataset can be rerun and checked against a declared numeric tolerance. Each sheet result points to a recorded run and its input. Cross-project access and audit are tested. |
| Imaging | Retrieve de-identified study metadata and images from a test PACS through DICOMweb. Begin with one exact scanner model and version from GE HealthCare or Siemens Healthineers. | Compare the model's conformance statement with the PACS capabilities. Validate study and series IDs, transfer syntaxes, access controls and failure handling on the test connection. Record verified model/version pairs. |
| Rehabilitation | Import completed session records through the supported export for a selected BTL model. Review the imported records with the treating team. | The clinic and vendor identify the supported export and required fields. A de-identified record imports with preserved units and timestamps. The clinic confirms mapping against its source record. |

The pilot should begin with EEG intake and the workbook. Use de-identified test data, keep outputs available for researcher or clinician review, and verify study permissions and audit before moving to clinical records. A device connector enters the catalog after testing against that exact device and software version.

Existing implementation references

- [AGI Sheet core](https://github.com/Web8kameleon-hub/Ultrawebthinkig-v2/blob/main/agisheet/src/core/AGISheetCore.ts)
- [Excel Core integration](https://github.com/Web8kameleon-hub/clisonix.com/blob/main/ocean-core/excel_core_integration.py)
- [MegaLayer execution and measured telemetry](https://github.com/Web8kameleon-hub/clisonix.com/blob/main/docs/releases/2026-11-08-blog-quality-gate-eeg-honesty-megalayer-measured.md)
- [GE HealthCare conformance statements](https://www.gehealthcare.com/en-us/products/interoperability/dicom-conformance-statements) and [Siemens Healthineers conformance statements](https://www.siemens-healthineers.com/services/it-standards/dicom)
- [EDF+ specification](https://www.edfplus.info/specs/edfplus.html) and [FHIR Provenance](https://hl7.org/fhir/provenance.html)
