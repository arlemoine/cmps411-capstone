# SOFTWARE REQUIREMENTS SPECIFICATION (SRS)

**Project Name:** MedAI - Healthcare AI Query System  
**Version:** 1.0  
**Prepared For:** CMPS Software Engineering Project  
**Prepared By:** Adriean Lemoine, Adam Rodi, Hunter Fernandez, Olisemeka Nmarkwe, Paul Stumpf 
**Date:** Spring 2026

---

## 1. Introduction

### a. Purpose

This Software Requirements Specification (SRS) defines the functional and non-functional requirements for the Healthcare AI Query System. The system consists of a chat-based web interface, a backend API, and integrated AI services that enable users to query clinical documents and patient data through natural language, combining RAG-powered document search and MCP-based database tools.

The intended audience includes software developers, testers, instructors, clients, and accessibility reviewers.

### b. Scope

The system will allow system users to:
- Ask natural language questions about clinical protocols, policies, and patient data
- Receive accurate answers combining document search (RAG) and live database queries (MCP)
- View source citations or relevant patient information when available

The system will allow administrators and team members to:
- Upload and manage documents for the Knowledge Base
- Define and manage MCP server tools for database access
- Monitor system performance, logs, and query results

All user-facing components must be accessible and usable within the web-based chat interface, following standard accessibility guidelines where applicable.

### c. Definitions, Acronyms, and Abbreviations

**ADA:** Americans with Disabilities Act  
**WCAG:** Web Content Accessibility Guidelines  
**API:** Application Programming Interface  
**UI:** User Interface  
**SRS:** Software Requirements Specification  
**RAG:** Retrieval-Augmented Generation  
**MCP:** Model Context Protocol  
**KB:** Knowledge Base  
**ECS:** Elastic Container Service

---

## 2. Overall Description

### a. Product Perspective

The system is a modular, service-oriented architecture designed to enable secure AI-assisted access to patient-related data. It consists of the following primary subsystems:

- **Backend API:** A Python-based RESTful API (e.g., FastAPI) responsible for authentication, data access, vector database operations, and orchestration of AI queries.
- **AI Services Layer:** Integration with managed foundation models (via AWS Bedrock) and a vector database to support retrieval-augmented generation (RAG).
- **Tooling Layer (MCP Servers):** A collection of standardized server-side tools that expose specific data retrieval and reasoning capabilities to the AI model.
- **Client Interfaces:** Lightweight web-based or internal-facing clients used by developers, analysts, or clinical staff to submit queries and review responses.

All subsystems must comply with accessibility and security requirements defined in later sections of this document.

### b. User Classes and Characteristics

**Clinical or Business Users:**
- Interact with the system to query patient-related data through natural language
- May use assistive technologies such as screen readers or keyboard navigation
- May require high-contrast displays or adjustable text sizing

**Technical Users (Developers / Analysts):**
- Configure data ingestion pipelines, MCP tools, and system integrations
- Comfortable with technical interfaces but still require accessible dashboards and documentation

**Administrative Users:**
- Manage system configuration, access control, and operational monitoring
- Require accessible management interfaces and readable system reports

### c. Operating Environment

- **Backend Runtime:** Docker containers running on AWS ECS (Fargate)
- **Client Access:** Modern web browsers (Chrome, Firefox, Edge, Safari)
- **Development Environment:** Cross-platform (Linux, macOS, Windows) using Docker-based workflows
- **Assistive Technologies:** Screen readers, screen magnifiers, keyboard-only navigation tools

### d. Design Constraints

- No core functionality may rely on mouse-only interactions
- No critical information may be conveyed by color alone
- AI responses must be explainable and traceable to retrieved source documents
- All data access must comply with privacy, security, and access-control constraints
- The system must be deployable using containerized infrastructure and infrastructure-as-code practices

---

## 3. Functional Requirements

### a. Natural Language Query Submission

- **FR-1:** The system shall allow users to submit patient-related queries using natural language input.
- **FR-2:** Query input fields shall be fully accessible via keyboard and compatible with screen readers.
- **FR-3:** The system shall not require hover-based or drag-and-drop interactions to submit queries.
- **FR-4:** Query submission errors or validation messages shall be displayed in text and announced to assistive technologies.

### b. Data Retrieval and AI Response Generation

- **FR-5:** The system shall retrieve relevant patient data using vector-based similarity search.
- **FR-6:** The system shall generate AI-assisted responses using retrieved data and a managed foundation model.
- **FR-7:** AI-generated responses shall be presented in a readable, logically ordered text format compatible with screen readers.
- **FR-8:** The system shall associate AI responses with source data references when available

**MCP Tool Invocation**
- **FR-9:** The system shall expose discrete MCP server tools that provide scoped access to specific data or functions.
- **FR-10:** Each MCP tool shall perform a single, well-defined task (e.g. retrieve labs, summarize notes, fetch encounters).
- **FR-11:** Each MCP tool shall be designed to be stateless and independently testable.
- **FR-12:** The system shall allow the AI model to invoke MCP tools programmatically based on query intent.
- **FR-13:** MCP tool failures shall be reported in text with meaningful error messages accessible to assistive technologies.

### c. Documentation and Operational Transparency

- **FR-14:** The system shall include documentation describing available MCP tools, including their purpose, inputs, outputs, and limitations.
- **FR-15:** The system shall provide high-level architectural documentation describing the interaction between the user interface, AI services, MCP servers, and data sources.
- **FR-16:** The system shall include deployment documentation sufficient to reproduce the system in a cloud environment.

### d. Results Review and Auditability

- **FR-17:** The system shall allow users to review AI responses without requiring visual-only cues.
- **FR-18:** The system shall log query execution, tool usage, and data access events for auditing purposes.
- **FR-19:** Users shall be able to view system-generated explanations or metadata associated with AI responses.

### e. Optional System Capabilities

- **FR-20:** The system shall allow users to log in using keyboard-only navigation.
- **FR-21:** All authentication input fields shall have programmatically associated labels.
- **FR-22:** Authentication and authorization errors shall be displayed in text and announced to assistive technologies.
- **FR-23:** If authentication is enabled, the system shall support role-based access control to restrict access to patient data and administrative functions.

---

## 4. External Interface Requirements

### a. User Interface Requirements

- All interactive elements shall be reachable using the Tab key
- Focus indicators shall be visible at all times
- Text shall be resizable up to 200 percent without loss of functionality
- Color contrast shall meet WCAG 2.1 Level AA standards
- Error messages shall be associated with their respective inputs

### b. API Interfaces

- API error responses shall be descriptive and structured
- APIs shall not require inaccessible authentication mechanisms

---

## 5. Non-Functional Requirements

### a. Usability Requirements

- **NFR-U1:** System instructions and feedback hall not rely on color, sound, or spatial position alone.
- **NFR-U2:** All system messages shall use clear, concise, and unambiguous language.
- **NFR-U3:** User interfaces shall support assistive technologies such as screen readers and keyboard-only navigation.

### b. Performance Requirements

- **NFR-P1:** The system should aim to respond within a reasonable timeframe suitable for interactive use.
- **NFR-P2:** Vector database retrieval operations shall complete within acceptable latency to support near real-time AI responses.

---

## 6. Error Handling

- Errors shall be presented in text
- Errors shall be announced to assistive technologies
- Users shall be given clear instructions to resolve errors
