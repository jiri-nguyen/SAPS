---
title: "§12 Glossary"
status: draft            # draft | in-review | approved | deprecated
owner: "Solution Architect (our company)"
reviewers: ["BA (TBD)", "Tech Lead (TBD)"]
last_updated: 2027-03-01
related: [MTG-20261114, MTG-20261121, MTG-20261128, DEC-012, DEC-015, DEC-033, DEC-055, DEC-080, DEC-081, DEC-082, SAPS-45, SAPS-48, ADR-0014, ADR-0001, ADR-0002, ADR-0003, ADR-0004, ADR-0005, ADR-0006, DEC-083, DEC-084, DEC-085, DEC-086, ADR-0016, ADR-0017]
---

# §12 Glossary

## 12.1 Domain Terms
> **Assumption:** the business meaning of trade PO and non-trade PO (goods for resale or production vs. indirect
> goods and services) follows common AP practice. The customer must confirm it. How the system tells them apart is
> stated by the customer ([MTG-20261121](../../01-requirements/meetings/2026-11-21-requirements-workshop.md) R8).

| Term | Definition | Vietnamese term | Synonyms (avoid) |
|---|---|---|---|
| 1-way matching | Validation of a non-PO invoice without a PO. In the PoC there are no automated checks: the invoice goes directly to an Accounting Member for manual review. | Đối chiếu 1 chiều | — |
| 2-way matching | Line-level comparison of a non-trade PO invoice with its purchase order: unit price within the price tolerance, quantity not above the PO quantity not yet invoiced. | Đối chiếu 2 chiều | — |
| 3-way matching | Line-level comparison of a trade PO invoice with its purchase order and goods receipts: unit price within the price tolerance, quantity not above the received-not-invoiced quantity. | Đối chiếu 3 chiều | — |
| Accounting Manager | Customer staff member who sets the approval routes, approves invoices as the approver of a level or as a fallback, sets the settings and the calendar of the company, and manages its Accounting Members and supplier contacts; the role is granted by a Platform Admin ([DEC-087](../../01-requirements/decision-log.md#dec-087)). | Kế toán trưởng / Trưởng phòng kế toán | Approver, manager |
| Accounting Member | Customer staff member who uploads invoices, reviews and updates exceptions manually, and checks the final result. | Nhân viên kế toán | Accountant, AP clerk |
| Accounts Payable | The process and ledger for amounts the company owes its vendors. | Công nợ phải trả | Payables |
| Approval | A decision (approve or reject) on one level of an invoice's approval route, for an invoice that needs approval (above the approval threshold, or a delayed non-PO invoice). Entity `Approval` ([data model](../data-model.md#approval)). | Phê duyệt | Sign-off |
| Approval threshold | Invoice total amount, tax included, above which Accounting Manager approval is required. Configurable by the Accounting Manager; default 300 USD ([DEC-015](../../01-requirements/decision-log.md#dec-015)). | Ngưỡng phê duyệt | Approval limit |
| Closed day | A day of the company's time zone on which its processing calendar holds new invoices ([SAPS-52](../../03-features/SAPS-52-processing-calendar.md)). | Ngày đóng xử lý | Blackout day |
| Completed | PoC final state after the Accounting Member confirmed the result: ready for posting. Phase 2 has no final review ([DEC-063](../../01-requirements/decision-log.md#dec-063)): invoices are Posted instead; Completed remains on invoices of earlier versions. Posting by hand and payment were outside Smart-AP-Suite ([SCP-OUT-03](../../01-requirements/scope.md#4-out-of-scope), [SCP-OUT-08](../../01-requirements/scope.md#4-out-of-scope)). | Hoàn tất | Paid, closed |
| Credit note | Vendor document that reduces an amount previously invoiced. Out of the PoC scope. | Hóa đơn điều chỉnh giảm | Credit memo |
| Delivery order | Vendor document that accompanies a delivery; its number is recorded on the goods receipt in the ERP. A trade PO invoice line carries it when the PO line has several goods receipts ([DEC-065](../../01-requirements/decision-log.md#dec-065)); in the PoC invoices did not ([DEC-034](../../01-requirements/decision-log.md#dec-034), superseded). | Phiếu giao hàng | DO, delivery note |
| Demo scenario | One end-to-end flow shown at the PoC demo, with an expected end state (DS-NN in the test strategy). | Kịch bản demo | Test case |
| Dummy data | Predefined test data that replaces a real data source in the PoC (invoice extraction results, ERP data). | Dữ liệu giả lập | Mock data, fake data |
| Dummy sample set | Invoice files with predefined extraction data used in the PoC; uploading any other file raises EX1 ([DEC-012](../../01-requirements/decision-log.md#dec-012)). | Bộ hóa đơn mẫu | Test invoices |
| Duplicate invoice | An invoice with the same vendor and invoice number as an invoice already in the system. | Hóa đơn trùng | — |
| Exception | A condition that stops automatic processing of an invoice and needs review by an Accounting Member. PoC exception types EX1–EX10: [DEC-033](../../01-requirements/decision-log.md#dec-033). | Ngoại lệ | Error, issue |
| ERP document number | Number of the document the ERP created when an invoice was posted; `MOCK-…` while the mock adapter runs ([DEC-064](../../01-requirements/decision-log.md#dec-064)). | Số chứng từ ERP | — |
| Posted | Final invoice state after the ERP accepted the posting; the invoice shows the ERP document number and the posting time ([SAPS-49](../../03-features/SAPS-49-straight-through-posting.md)). | Đã hạch toán | — |
| Posting | Invoice state between a passed workflow (and approval) and the answer of the ERP; the posting waits on closed days of the processing calendar ([DEC-063](../../01-requirements/decision-log.md#dec-063), [DEC-070](../../01-requirements/decision-log.md#dec-070)). | Đang hạch toán | — |
| GL account | General ledger account the reviewer enters per line of a non-PO invoice; a value from the company's list in the ERP ([DEC-074](../../01-requirements/decision-log.md#dec-074)). | Tài khoản kế toán | G/L account |
| Cost center | Organizational unit a line of a non-PO invoice is charged to; entered with the GL account. | Trung tâm chi phí | — |
| Accounting assignment | The GL account and cost center of an invoice line; required to confirm the review of a non-PO invoice; sent with the posting. | Phân bổ hạch toán | — |
| Confirm review | Action of the Accounting Member that closes EX2 of a non-PO invoice; the workflow does not run again ([DEC-076](../../01-requirements/decision-log.md#dec-076)). | Xác nhận rà soát | — |
| Approval route | The levels an invoice that needs approval goes through, with the approvers of each level; one route per invoice type (Non-trade PO, Non-PO) and company, set by the Accounting Manager on one screen ([DEC-077](../../01-requirements/decision-log.md#dec-077)). Entities `ApprovalRoute`, `ApprovalRouteApprover` ([data model](../data-model.md#approvalroute)). | Luồng phê duyệt | Approval workflow |
| Approval level | One step of an approval route, 1 – 5 in order; one approver of the level decides ([DEC-078](../../01-requirements/decision-log.md#dec-078)). | Cấp phê duyệt | Approval step |
| Approver | An Accounting Member or Accounting Manager named on a level of an approval route. | Người phê duyệt | — |
| Default route | The route of a company that has not set one: one level, decided by any Accounting Manager ([DEC-079](../../01-requirements/decision-log.md#dec-079)). | Luồng phê duyệt mặc định | — |
| Fallback approval | A decision at a level by an Accounting Manager who is not named on it; the invoice shows "as fallback" ([DEC-078](../../01-requirements/decision-log.md#dec-078)). | Phê duyệt thay | — |
| Approval reason | Why an invoice waits for the Accounting Manager: `ABOVE_THRESHOLD` or `DELAYED_INVOICE` ([DEC-075](../../01-requirements/decision-log.md#dec-075)). | Lý do phê duyệt | — |
| Exception queue | Shared list of invoices in status Exception; any available Accounting Member picks one up. | Hàng đợi ngoại lệ | Inbox, task list |
| Extracted invoice | Invoice data returned by the Extraction Port for an uploaded file ([data model](../data-model.md#42-external-entities-read-through-ports-not-stored)). | Dữ liệu hóa đơn đã trích xuất | OCR result |
| Delayed invoice | A non-trade PO invoice dated more than 3 calendar months before today in the company's time zone, or without an invoice date; raises EX15 ([DEC-073](../../01-requirements/decision-log.md#dec-073)). | Hóa đơn trễ hạn | — |
| Late PO | A non-trade PO dated after the invoice that refers to it; raises EX14 on the line ([DEC-072](../../01-requirements/decision-log.md#dec-072)). | PO lập muộn | — |
| Open PO | A purchase order that the ERP has not closed and that still has a line with quantity left to invoice; only open POs are matched, others raise EX4 ([DEC-067](../../01-requirements/decision-log.md#dec-067)). | PO đang mở | — |
| Purchasing info record | Agreed unit price of a material for a vendor, valid in a period; the reference price of trade PO invoice lines ([DEC-066](../../01-requirements/decision-log.md#dec-066)). | Bản ghi thông tin mua hàng | PIR |
| Received lot | The goods received under one delivery order number for a PO line; a trade PO invoice line is matched against one lot ([DEC-065](../../01-requirements/decision-log.md#dec-065)). | Lô hàng đã nhận | Lot |
| Goods Receipt | Record that ordered goods were received, used in 3-way matching. | Phiếu nhập kho | GRN, receiving report |
| GR-based invoice verification | Matching where each invoice line references a specific goods receipt; a candidate after the PoC ([SCP-OUT-13](../../01-requirements/scope.md#4-out-of-scope)). | Đối chiếu theo từng phiếu nhập kho | — |
| GR/IR clearing account | ERP account that holds goods received but not yet invoiced (and the reverse) until the invoice is posted. | Tài khoản trung gian hàng đã nhận chưa có hóa đơn | — |
| Invoice | Vendor document requesting payment, uploaded as PDF or image. | Hóa đơn | Bill |
| Invoice data extraction | Reading invoice fields from the uploaded file. In the PoC, the results come from dummy data. | Trích xuất dữ liệu hóa đơn | OCR, scanning |
| Invoice event | Audit record of a status change or user action on an invoice. Entity `InvoiceEvent`. | Sự kiện hóa đơn | Log entry |
| Invoice line | One line of an invoice; matched against its PO line. Entity `InvoiceLine`. | Dòng hóa đơn | Line item |
| Invoice type | Classification of an invoice as non-PO, non-trade PO or trade PO; it decides the matching method. | Loại hóa đơn | — |
| Matching settings | Price tolerance and approval threshold; changed only by the Accounting Manager ([DEC-015](../../01-requirements/decision-log.md#dec-015)). | Cấu hình đối chiếu | Parameters |
| Non-PO invoice | Invoice without a PO number; processed with 1-way matching. | Hóa đơn không có PO | — |
| Non-trade PO invoice | Invoice whose PO number starts with `1`; processed with 2-way matching. Usually for indirect goods or services. | Hóa đơn PO phi thương mại | Indirect PO invoice |
| Notification | In-app message to one user about an invoice that needs action. Entity `Notification`. | Thông báo | Alert |
| Partial invoicing | Invoicing part of a PO line quantity; allowed as long as the quantity does not exceed the expected quantity ([DEC-032](../../01-requirements/decision-log.md#dec-032)). | Xuất hóa đơn từng phần | Partial billing |
| PO number | Identifier of a purchase order: 7 characters, digits only. The first digit gives the PO type. | Số PO | PO ID |
| Price tolerance | Maximum allowed difference between the invoice unit price and the PO unit price on a line. Configurable by the Accounting Manager; default 0.5 USD ([DEC-015](../../01-requirements/decision-log.md#dec-015)). | Sai lệch giá cho phép | Price variance |
| On hold | Invoice state: received on a closed day and waiting to be processed; released at the end of the closed period or by an Accounting Manager ("Process now"). | Đang tạm giữ | Paused, Held |
| Processing calendar | The days on which a company does not process new invoices, set by its Accounting Manager with monthly ranges, weekdays and specific dates. Entity `ProcessingCalendarRule` ([DEC-062](../../01-requirements/decision-log.md#dec-062)). | Lịch xử lý | Schedule, Blackout calendar |
| Processing job | Unit of background work (process or re-match an invoice), sent as a message to the SAPS Message Broker and run by the SAPS Worker. Not stored as an entity. | Tác vụ xử lý | Task |
| Product Owner | The customer's single representative and decision maker for Smart-AP-Suite. | Chủ sản phẩm | Customer representative |
| Proof of Concept | First project phase: a locally run demo of the end-to-end flow, using dummy data. | Bản thử nghiệm khái niệm | Prototype, pilot |
| Purchase Order | Buyer document authorizing a purchase from a vendor. | Đơn đặt hàng | — |
| Received-not-invoiced quantity | Quantity received on goods receipts for a PO line minus the quantity already invoiced for that line. | Số lượng đã nhận chưa xuất hóa đơn | Open GR quantity |
| Rejected | Final invoice state after a rejection by the Accounting Manager or an Accounting Member ([DEC-014](../../01-requirements/decision-log.md#dec-014)). | Bị từ chối | Cancelled |
| Inbound mail | A mail read from a company mailbox; one record per mail makes the import exactly-once. Entity `InboundMail` ([SAPS-45](../../03-features/SAPS-45-mailbox-intake.md)). | Thư đến | Email record |
| Intake channel | How an invoice entered the system: `UPLOAD` by a user or `MAIL` from a company mailbox. | Kênh tiếp nhận | — |
| Mailbox | The e-mail address of a company where vendors send invoices; the mailbox sets the company of the invoices ([DEC-055](../../01-requirements/decision-log.md#dec-055)). | Hộp thư | Inbox |
| Tenant | A customer company served by Smart-AP-Suite; its data is separated from other tenants. The PoC has one tenant ([ADR-0007](../adr/0007-prepare-data-model-for-tenants.md)). Status Onboarding, Active or Suspended ([DEC-083](../../01-requirements/decision-log.md#dec-083)). In the user interface: "company". | Khách hàng thuê bao | Client, customer |
| Trade PO invoice | Invoice whose PO number starts with `0`; processed with 3-way matching. Usually for goods for resale or production. | Hóa đơn PO thương mại | Direct PO invoice |
| User account | Sign-in identity of a person (employee or supplier contact), identified by the Keycloak issuer and subject and, for employees, the Global ID. Access comes from memberships, not from the account. Entity `UserAccount`. | Tài khoản người dùng | Login |
| User session | A signed-in browser session, identified by the HttpOnly cookie `saps_session`. Entity `UserSession` ([ADR-0008](../adr/0008-use-session-cookies-for-authentication.md)). | Phiên đăng nhập | Login session |
| Vendor | Supplier that issues invoices; read from the ERP through the ERP Data Port. | Nhà cung cấp | Supplier |
| Platform Admin | Group IT staff member who registers companies, manages their Accounting Managers, switches companies to Active (go-live) and suspends them; sees no invoice data and holds no membership. Granted in Keycloak ([DEC-087](../../01-requirements/decision-log.md#dec-087), [ADR-0017](../adr/0017-authorize-users-with-platform-managed-managers.md)). | Quản trị nền tảng | Super admin, system admin |
| Supplier User | Role of a supplier contact: a person of a vendor who signs in to see the invoices of that vendor and ask the accounting team questions, in each company it is invited to. After Phase 2 ([DEC-086](../../01-requirements/decision-log.md#dec-086)). | Người dùng nhà cung cấp | Vendor user, supplier portal user |
| Membership | The link between a user account and a company with one role (and a vendor for a Supplier User); status Invited, Active or Deactivated. Entity `Membership` ([ADR-0017](../adr/0017-authorize-users-with-platform-managed-managers.md)). | Tư cách thành viên | Assignment, user role |
| Invitation | A pending membership for an e-mail address, matched at the first sign-in. Entity `Invitation` ([ADR-0017](../adr/0017-authorize-users-with-platform-managed-managers.md)). | Lời mời | — |
| Group Authenticator | The group's common sign-in service where employees authenticate with Global ID or e-mail address and password; brokered by Keycloak through OpenID Connect or SAML ([DEC-084](../../01-requirements/decision-log.md#dec-084)). | Hệ thống xác thực tập đoàn | Group IdP, SSO |
| Global ID | Unchangeable identifier of an employee in the Group Authenticator; the key that links an employee to a user account ([DEC-084](../../01-requirements/decision-log.md#dec-084)). | Global ID | Employee number |
| Company switcher | Control in the SAPS Web App with which a supplier contact with several memberships selects the active company ([DEC-086](../../01-requirements/decision-log.md#dec-086)). | Chuyển công ty | Tenant picker |
| Permission | A named right such as `invoice.approve`; each role has a fixed set ([ADR-0017](../adr/0017-authorize-users-with-platform-managed-managers.md)). Operations declare their permissions in `x-permissions`. | Quyền | Privilege, scope |
| Access audit log | Record of every change of a company, membership, invitation or role ([NFR-SEC-002](../../01-requirements/nfr.md#nfr-sec-002)). Entity `AccessAuditEvent`. | Nhật ký thay đổi quyền | Security log |

## 12.2 Architecture Element Names
| Name | C4 type | Description | Appears in |
|---|---|---|---|
| Accounting Manager | Person | Sets the approval routes; approves invoices as a named approver or as a fallback. | L1, L2 |
| Accounting Member | Person | Uploads invoices, handles exceptions, checks the final result. | L1, L2 |
| Dummy ERP Adapter | Component | PoC implementation of the ERP Data Port; reads fixture files ([ADR-0001](../adr/0001-isolate-extraction-and-erp-behind-ports.md)). | L3 |
| Dummy Extraction Adapter | Component | PoC implementation of the Extraction Port; reads fixture files ([ADR-0001](../adr/0001-isolate-extraction-and-erp-behind-ports.md)). | L3 |
| IMAP Mail Adapter | Component | Implementation of the Mailbox Port for the local test mail server over IMAP ([ADR-0012](../adr/0012-read-invoice-mailboxes-through-a-mail-port.md)); a Microsoft Graph adapter for Outlook comes later. | L3 |
| ERP Posting Port | Component | Interface in the SAPS Worker codebase that posts an invoice to the ERP with the invoice ID as idempotency key; implemented by the Mock ERP Posting Adapter or the MuleSoft Posting Adapter ([ADR-0013](../adr/0013-post-invoices-through-an-erp-posting-port.md), [ADR-0014](../adr/0014-read-erp-data-through-mulesoft-mcp-tools.md)). | L3 |
| ERP Data Port | Component | Interface in the SAPS API / SAPS Worker codebase that provides purchase orders, goods receipts, purchasing info records and accounting values; implemented by the Dummy ERP Adapter or the MuleSoft MCP ERP Adapter. | L3 |
| Extraction Port | Component | Interface in the SAPS API / SAPS Worker codebase that provides extracted invoice data for an uploaded file. | L3 |
| File Storage Port | Component | Interface for storing and reading invoice files (S3 API) ([ADR-0006](../adr/0006-store-invoice-files-in-seaweedfs.md)). | L3 |
| Invoice Extraction Service | External System | OCR / AI service that extracts invoice data after the PoC; product TBD. Replaced by the Dummy Extraction Adapter in the PoC. | L1, L2 |
| Job Queue Port | Component | Interface for sending and receiving processing jobs; Dramatiq on Redis in the PoC ([ADR-0004](../adr/0004-process-invoices-in-background-worker.md)). | L3 |
| MuleSoft | External System | Customer integration layer in front of the SAP ERP. Offers MCP Tools for reading ERP data and an API for posting invoices ([CON-03](02-constraints.md), [DEC-080](../../01-requirements/decision-log.md#dec-080)). Formerly "MuleSoft APIs". | L1, L2 |
| MCP Tool | Interface | A named operation of an MCP server with a JSON Schema for its input and its output; MuleSoft offers the ERP reads as MCP Tools ([DEC-080](../../01-requirements/decision-log.md#dec-080)). | L2 |
| MuleSoft MCP ERP Adapter | Component | Implementation of the ERP Data Port that calls the MuleSoft MCP Tools as a plain MCP client, without an LLM ([ADR-0014](../adr/0014-read-erp-data-through-mulesoft-mcp-tools.md)). | L3 |
| MuleSoft Posting Adapter | Component | Implementation of the ERP Posting Port that posts invoices through the MuleSoft API with the invoice ID as idempotency key ([ADR-0014](../adr/0014-read-erp-data-through-mulesoft-mcp-tools.md)). | L3 |
| Mock MuleSoft | Container | Development and CI stand-in for MuleSoft in Docker Compose: invented MCP Tools and posting API, from the Dummy ERP data ([DEC-082](../../01-requirements/decision-log.md#dec-082)). | L2 |
| Local ERP Agent | Development tool | Script on a developer machine that lets an LLM in Ollama answer questions through the MCP Tools of the Mock MuleSoft; not part of the product ([DEC-081](../../01-requirements/decision-log.md#dec-081)). | — |
| SAP ERP | External System | SAP ECC or SAP S/4HANA holding purchase orders, goods receipts and vendors; reached through MuleSoft. | L1, L2 |
| Mailbox Port | Component | Interface in the SAPS Worker codebase to list, read and move the mails of a company mailbox ([ADR-0012](../adr/0012-read-invoice-mailboxes-through-a-mail-port.md)). | L3 |
| Keycloak | Container | Identity provider for single sign-on: realm `saps`, a group per company, realm roles Accounting Member and Accounting Manager ([ADR-0010](../adr/0010-use-one-keycloak-realm-with-company-groups.md), [ADR-0011](../adr/0011-sign-in-through-keycloak-with-a-server-side-session.md)). | L2 |
| Test Mail Server | Container | GreenMail (SMTP and IMAP) in Docker Compose that stands in for the company mailboxes in the demo and the tests ([ADR-0012](../adr/0012-read-invoice-mailboxes-through-a-mail-port.md)). | L2 |
| SAPS API | Container | Python/FastAPI backend: upload, invoice workflow, approvals, settings, notifications ([ADR-0002](../adr/0002-use-python-fastapi-and-react.md)). | L2, L3 |
| SAPS Database | Container | PostgreSQL database: invoices, matching results and workflow state ([ADR-0003](../adr/0003-use-postgresql-and-docker-compose.md)). | L2 |
| SAPS File Storage | Container | SeaweedFS object storage with S3 API for uploaded invoice files ([ADR-0006](../adr/0006-store-invoice-files-in-seaweedfs.md)). | L2 |
| SAPS Message Broker | Container | Redis: queues processing messages for the SAPS Worker ([ADR-0004](../adr/0004-process-invoices-in-background-worker.md)). | L2 |
| SAPS Web App | Container | React single-page application for Accounting Members and Accounting Managers ([ADR-0002](../adr/0002-use-python-fastapi-and-react.md)). | L2 |
| SAPS Worker | Container | Python / Dramatiq background worker: extraction, duplicate check, matching, sweeper, mail intake ([ADR-0004](../adr/0004-process-invoices-in-background-worker.md)). | L2 |
| Smart-AP-Suite | Software System | Automates the Accounts Payable flow: invoice upload, extraction, matching, exception review, approval. | L1, L2 |

## 12.3 Abbreviations
| Abbreviation | Meaning |
|---|---|
| ADR | Architecture Decision Record |
| AOF | Append-Only File (Redis persistence mode) |
| AP | Accounts Payable |
| API | Application Programming Interface |
| CSRF | Cross-Site Request Forgery |
| DO | Delivery order |
| DS | Demo scenario (test strategy) |
| E2E | End-to-end (test) |
| ECC | SAP ERP Central Component |
| ERP | Enterprise Resource Planning |
| GR | Goods Receipt |
| GR/IR | Goods Receipt / Invoice Receipt |
| MCP | Model Context Protocol |
| ORM | Object-Relational Mapping |
| PO | Purchase Order |
| PoC | Proof of Concept |
| S/4HANA | SAP S/4HANA, SAP's current ERP suite |
| S3 | Amazon Simple Storage Service; also the de-facto object storage API |
| SAPS | Smart-AP-Suite (project code) |
| SHA-256 | Secure Hash Algorithm, 256-bit; used to identify dummy sample files |
| SSO | Single Sign-On |
| USD | United States dollar |
