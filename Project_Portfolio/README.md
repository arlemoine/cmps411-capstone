# Project Portfolio - MedAI
## CMPS 4110 Capstone I - Spring 2026

**Client:** Document Storage Systems, Inc. (DSS Inc.)  
**Team:** Adriean Lemoine, Adam Rodi, Hunter Fernandez, Olisemeka Nmarkwe, Paul Stumpf 

---

## Portfolio Contents

This portfolio contains all final deliverables for the MedAI Healthcare AI Query System capstone project.

### 1. Feasibility Study (`feasibility_study.md`)
A comprehensive feasibility report covering:
- Team composition and client background
- Problem statement and proposed solution
- Benefits and requirements analysis
- Technical feasibility assessment
- Project scope and deliverables
- Timeline and milestones
- Visibility and communication plan
- Risk analysis and mitigation strategies
- Conclusion and recommendation

### 2. Project Dossier (`project_dossier.md`)
A detailed project retrospective including:
- Executive summary
- Team member roles and contributions
- Complete project timeline (week-by-week)
- Development methodology (sprints, version control, deployment)
- Technical architecture and component descriptions
- Key technical decisions and rationale
- Security measures implemented
- Challenges encountered and lessons learned
- Outcomes and achievements
- Recommendations for future work

### 3. Software Requirements Specification (SRS)
Located at: `../Class_Docs/srs.pdf`

The SRS document was completed on February 5, 2026. It defines all functional and non-functional requirements for the system, including accessibility constraints, performance expectations, and security requirements.

---

## Project Overview

MedAI is an AI-powered healthcare information system that bridges unstructured clinical documents and structured patient databases through a single chat-based interface. Healthcare professionals can ask questions in natural language and receive complete, contextualized answers that automatically combine information from both sources.

### Core Technologies
- **RAG (Retrieval-Augmented Generation):** AWS Bedrock Knowledge Base with Titan Embeddings for semantic document search
- **MCP (Model Context Protocol):** Discrete database query tools for safe, scoped patient data access
- **Chat Interface:** React + TypeScript frontend with WCAG 2.1 Level AA accessibility compliance
- **Backend:** Python (FastAPI) orchestrator for query routing and response synthesis
- **Infrastructure:** AWS ECS/Fargate, RDS PostgreSQL, Terraform for infrastructure-as-code

### Key Achievements
- ✓ Deployed working system to AWS (live demonstration May 7, 2026)
- ✓ Integrated RAG and MCP for unified query handling
- ✓ Implemented security features blocking prompt injection and unauthorized data access
- ✓ Met all milestone deadlines throughout 14-week development period
- ✓ Stayed within $1,600/month budget allocation
- ✓ Delivered accessible interface compliant with WCAG guidelines

---

## Team Members

- **Adriean Lemoine** - Team Leader, Infrastructure Lead
- **Paul Stumpf** - Frontend Lead
- **Adam Rodi** - Orchestrator Lead
- **Hunter Fernandez** - Support
- **Olisemeka Nmarkwe** - MCP Lead

---

## Project Timeline

| Date | Milestone |
|------|-----------|
| January 29, 2026 | Project kickoff |
| February 5, 2026 | Requirements gathered, SRS completed |
| February 12, 2026 | Design completed |
| February 19 - March 26, 2026 | Sprints 1-6 (local development) |
| March 12, 2026 | Midterm prototype presentation |
| March 19 - May 7, 2026 | Sprints 7-12 (AWS deployment) |
| May 7, 2026 | Final presentation and demo |
| May 8, 2026 | Portfolio submission |

---

## Documentation Structure

```
Project_Portfolio/
├── README.md                 # This file - portfolio overview
├── feasibility_study.md      # Comprehensive feasibility report
└── project_dossier.md        # Detailed project retrospective
```

Additional project documentation is located in the main repository:
- `../CMPS411/README.md` - System overview and quick start
- `../CMPS411/docs/` - Architecture, setup, and component docs
- `../Class_Docs/srs.pdf` - Software Requirements Specification

---

## Client Information

**Organization:** Document Storage Systems, Inc. (DSS Inc.)  
**Location:** North Palm Beach, Florida  
**Industry:** Health Information Technology (HIT)

DSS Inc. is a private healthcare technology company founded in 1991, specializing in digital transformation for federal and public health organizations. They are best known for their long-standing partnership with the Department of Veterans Affairs, focusing on VistA electronic health record system modernization.

This capstone project serves as a proof-of-concept for DSS Inc. to evaluate AI integration with federal healthcare systems, particularly exploring how modern AI services (AWS Bedrock) can make legacy healthcare data more accessible through natural language interfaces.

---

## Repository and Source Code

**Repository Location:** `/home/adriean/Projects/CMPS411/CMPS411/`

The complete source code, infrastructure definitions, and technical documentation are maintained in the main project repository. The repository includes:
- Chat UI (React + TypeScript)
- LLM Orchestrator (Python)
- MCP Server (Python)
- Infrastructure (Terraform)
- Docker Compose for local development
- Comprehensive component-level documentation

---

## Instructor and Course Information

**Course:** CMPS 4110 - Capstone I  
**Instructor:** Dr. Ghassan Alkadi  
**Institution:** Southeastern Louisiana University  
**Semester:** Spring 2026

---

## Portfolio Submission

**Submitted By:** Adriean Lemoine (Team Leader)  
**Submission Date:** May 8, 2026  
**Project Status:** Complete and Delivered

This portfolio represents the culmination of 14 weeks of collaborative software engineering work. All major deliverables were completed on schedule, and the system was successfully demonstrated to the client on May 7, 2026.

---

## Questions or Contact

For questions about this portfolio or the MedAI project, please contact the team leader through the course instructor.
