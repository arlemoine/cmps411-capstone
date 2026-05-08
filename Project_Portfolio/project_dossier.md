# PROJECT DOSSIER
## MedAI - Healthcare AI Query System

**Project Name:** MedAI - Healthcare AI Query System  
**Course:** CMPS 4110 - Capstone I  
**Semester:** Spring 2026  
**Team Number:** Team #8  
**Client:** Document Storage Systems, Inc. (DSS Inc.)  
**Team Leader:** Adriean Lemoine

---

## Executive Summary

MedAI is an AI-powered healthcare information system that bridges the gap between unstructured clinical documents and structured patient databases. Healthcare professionals can ask questions in natural language and receive complete, contextualized answers that combine information from both data sources automatically.

The system uses AWS Bedrock for AI capabilities, implementing Retrieval-Augmented Generation (RAG) for document search and Model Context Protocol (MCP) for database queries. A React-based chat interface provides the user-facing layer, while a Python orchestrator handles query routing and response synthesis.

The project was completed over 14 weeks (January 29 - May 8, 2026) by a five-person team. The system was successfully deployed to AWS and demonstrated to DSS Inc. on May 7, 2026. All major milestones were met on schedule.

---

## Team Composition

### Team Leader: Adriean Lemoine (Infrastructure Lead)
**Responsibilities:**
- AWS infrastructure design and deployment (Terraform)
- ECS/Fargate configuration and container orchestration
- RDS database provisioning and network architecture
- CI/CD pipeline setup
- Integration testing and system-level debugging
- Team coordination and client communication

**Key Contributions:**
- Designed and implemented AWS production environment
- Created Docker Compose setup for local development
- Resolved networking and IAM permission issues for Bedrock integration
- Led weekly team meetings and bi-weekly client presentations
- Coordinated integration between all system components

---

### Paul Stumpf (Frontend Lead)
**Responsibilities:**
- React + TypeScript chat UI development
- Accessibility compliance (WCAG 2.1 Level AA)
- User experience design and interaction flows
- API integration with backend services
- Frontend deployment configuration

**Key Contributions:**
- Built accessible chat interface with keyboard navigation support
- Implemented query submission and response rendering
- Ensured color contrast and screen reader compatibility
- Designed responsive layout for various screen sizes
- Created error handling and loading states

---

### Adam Rodi (Orchestrator Lead)
**Responsibilities:**
- LLM Orchestrator service design and implementation
- Query routing logic (determining when to use RAG, MCP, or both)
- AWS Bedrock API integration
- Response synthesis from multiple data sources
- Prompt engineering and model interaction

**Key Contributions:**
- Implemented intelligent query classification system
- Integrated Claude model via AWS Bedrock API
- Built response synthesis logic combining RAG and MCP results
- Designed prompt injection detection and blocking
- Created orchestrator observability dashboard

---

### Olisemeka Nmarkwe (MCP Lead)
**Responsibilities:**
- MCP server implementation following Model Context Protocol specification
- Database query tool development (8-10 discrete tools)
- Tool testing and documentation
- Database schema design and migrations
- MCP protocol compliance

**Key Contributions:**
- Built MCP server with patient data tools (demographics, labs, medications, encounters)
- Implemented stateless, independently testable tool architecture
- Created tool catalog documentation
- Ensured read-only database access for security
- Developed unit tests for all MCP tools

---

### Hunter Fernandez (Support)
**Responsibilities:**
- RAG pipeline support and document ingestion
- Integration testing across components
- Documentation writing and organization
- Bug fixing and quality assurance
- Component-level README creation

**Key Contributions:**
- Assisted with AWS Bedrock Knowledge Base configuration
- Uploaded and organized clinical documents for RAG
- Wrote architecture documentation and deployment guides
- Conducted end-to-end testing of query flows
- Created demo queries for final presentation

---

## Project Timeline

### Week 1 (January 29 - February 4, 2026)
**Milestone:** Project Kickoff  
**Activities:**
- Team formation and role assignment
- Initial meeting with instructor/DSS Inc. representative
- Problem space research (RAG, MCP, Bedrock)
- Technology stack selection discussion

**Deliverables:**
- Team roster
- Preliminary project scope outline

---

### Week 2 (February 5 - February 11, 2026)
**Milestone:** Requirements Gathered  
**Activities:**
- Requirements elicitation sessions
- SRS document drafting
- Functional and non-functional requirements definition
- Accessibility requirements research (WCAG guidelines)

**Deliverables:**
- Software Requirements Specification (SRS) document
- Client sign-off on SRS

---

### Week 3 (February 12 - February 18, 2026)
**Milestone:** Design Completed  
**Activities:**
- Architecture design sessions
- Component interaction diagrams
- Technology stack finalization (React, Python, Bedrock, Terraform)
- API contract definitions between components
- Design presentation to instructor

**Deliverables:**
- System architecture diagram
- Design document with component descriptions
- API contract specifications

---

### Weeks 4-9 (February 19 - March 26, 2026)
**Milestone:** Sprints 1-6 (Iterative Development)  
**Activities:**
- Sprint 1-2: Chat UI foundation, Docker Compose setup, initial database schema
- Sprint 3-4: RAG pipeline with Bedrock Knowledge Base, MCP server development
- Sprint 5-6: Orchestrator routing logic, component integration testing

**Deliverables:**
- Working local environment (Docker Compose)
- Basic chat interface
- RAG document search capability
- Initial MCP tools (patient demographics, labs)
- Orchestrator query routing

**Presentations:**
- Bi-weekly in-class progress update (February 26)
- Bi-weekly in-class progress update (March 12) - **Midterm Prototype Presentation**

---

### Week 10 (March 12, 2026)
**Milestone:** Midterm Presentation  
**Activities:**
- Live demonstration of local Docker Compose environment
- Demo: RAG document search with source citations
- Demo: MCP database query for patient data
- Client feedback session

**Deliverables:**
- Midterm presentation slides
- Working prototype demonstration

**Feedback Received:**
- Suggestion to add security demo for final presentation
- Request to improve UI loading states for better user feedback
- Confirmation that core approach is sound

---

### Weeks 11-15 (March 19 - May 7, 2026)
**Milestone:** Sprints 7-12 (AWS Deployment and Finalization)  
**Activities:**
- Sprint 7-8: Terraform infrastructure setup, ECR container registry, ECS/Fargate deployment
- Sprint 9-10: RDS database provisioning, VPC networking, IAM permissions for Bedrock
- Sprint 11-12: Security features (prompt injection protection), observability dashboards, final integration testing

**Deliverables:**
- AWS production environment (ECS, RDS, Bedrock, CloudWatch)
- Deployed chat interface accessible via HTTPS
- Security demonstrations (blocked prompt injection, SQL injection)
- CloudWatch dashboards for monitoring
- Complete documentation package

**Presentations:**
- Bi-weekly in-class progress update (March 26)
- Bi-weekly in-class progress update (April 9)
- Bi-weekly in-class progress update (April 23)

---

### Week 16 (May 7, 2026)
**Milestone:** Final Presentation  
**Activities:**
- Live demonstration of deployed AWS system
- Demo 1: Maintaining context window (patient data + clinical documents)
- Demo 2: Malicious access - prompt injection (blocked)
- Demo 3: Malicious access - PII unauthorized access (blocked)
- Q&A with instructor and classmates

**Deliverables:**
- Final presentation slides
- Live system demonstration
- Client acceptance and project approval

---

### Week 17 (May 8, 2026)
**Milestone:** Portfolio Submission  
**Activities:**
- Feasibility study document finalization
- Project dossier compilation
- Meeting logs and documentation assembly
- Final portfolio submission

**Deliverables:**
- Feasibility Study
- Project Dossier (this document)
- Complete project portfolio

---

## Development Methodology

### Sprint-Based Workflow (Jira)
The team followed a weekly sprint cadence throughout the project. Each sprint began with a planning session during the Friday team meeting, where tasks were assigned based on component priorities and dependencies. Jira was used to track:
- Sprint backlogs and task assignments
- Task status (To Do, In Progress, In Review, Done)
- Sprint burndown for velocity tracking
- Blocker identification and escalation

Sprint retrospectives were conducted at the end of each sprint to identify what went well and what could be improved. This iterative approach allowed the team to adjust priorities quickly when integration issues or learning curves emerged.

### Version Control (Git)
The team used Git with a feature-branch workflow:
- `main` branch: stable, deployable code
- Feature branches: component-specific development (e.g., `frontend/chat-ui`, `backend/orchestrator`, `mcp/patient-tools`)
- Pull requests required review by at least one other team member before merging
- Commit messages followed conventional format (e.g., `feat: add patient demographics tool`)

### Local Development (Docker Compose)
All components could be run locally using Docker Compose, which replicated the production environment structure:
- Chat UI (React + TypeScript, port 3000)
- LLM Orchestrator (Python FastAPI, port 8000)
- MCP Server (Python, port 8080)
- PostgreSQL database (port 5432)

This setup allowed independent component development while enabling full-stack integration testing before AWS deployment.

### Production Deployment (AWS)
The production environment was deployed using Terraform and consisted of:
- **Compute:** ECS (Fargate) services for Chat UI, Orchestrator, MCP Server
- **Storage:** RDS PostgreSQL for patient data, S3 for clinical documents
- **AI/ML:** AWS Bedrock (Claude model, Titan Embeddings, Knowledge Base)
- **Networking:** VPC with public and private subnets, Application Load Balancer, NAT Gateway
- **Observability:** CloudWatch logs, metrics, and dashboards

Infrastructure-as-code (Terraform) ensured the environment could be reproduced consistently and version-controlled alongside application code.

---

## Technical Architecture

### System Components

**1. Chat UI (Frontend)**
- **Technology:** React, TypeScript, Vite
- **Purpose:** User-facing chat interface for submitting queries and viewing responses
- **Key Features:**
  - Accessible keyboard navigation (WCAG 2.1 Level AA)
  - Real-time query submission and response rendering
  - Loading states and error handling
  - Source citation display for RAG results
- **Deployment:** ECS Fargate container, port 3000

**2. LLM Orchestrator (Backend)**
- **Technology:** Python, FastAPI
- **Purpose:** Query routing, Bedrock API integration, response synthesis
- **Key Features:**
  - Intelligent query classification (RAG, MCP, or both)
  - AWS Bedrock Claude model integration
  - Prompt injection detection and blocking
  - Response synthesis from multiple data sources
  - Structured logging for observability
- **Deployment:** ECS Fargate container, port 8000

**3. MCP Server**
- **Technology:** Python, MCP protocol
- **Purpose:** Expose database operations as discrete AI-callable tools
- **Key Features:**
  - 8-10 stateless, independently testable tools
  - Read-only database access
  - Tools: patient demographics, lab results, medications, encounter history, aggregate statistics
  - Error handling with descriptive messages
- **Deployment:** ECS Fargate container, port 8080

**4. AWS Bedrock Knowledge Base (RAG)**
- **Technology:** AWS Bedrock, Titan Embeddings, S3
- **Purpose:** Semantic search over clinical documents
- **Key Features:**
  - Document ingestion from S3
  - Vector embedding and storage
  - Similarity-based retrieval
  - Source citation in responses
- **Deployment:** Managed AWS service

**5. Database (RDS PostgreSQL)**
- **Technology:** PostgreSQL, AWS RDS Serverless
- **Purpose:** Patient data storage
- **Schema:** Patients, labs, medications, encounters, diagnoses
- **Deployment:** Private subnet, accessed only by MCP Server

**6. Observability (CloudWatch)**
- **Technology:** AWS CloudWatch
- **Purpose:** Logging, metrics, alarms
- **Features:**
  - Service-level logs (Chat UI, Orchestrator, MCP Server)
  - Custom metrics (query latency, error rates)
  - Dashboards for system health
  - Alarms for error spikes or service downtime

---

## Key Technical Decisions

### Decision 1: AWS Bedrock for AI Services
**Rationale:** Bedrock provides managed foundation models (Claude, Titan) without requiring model training or hosting infrastructure. This aligned with the project timeline and budget, allowing the team to focus on integration rather than AI operations.

**Alternatives Considered:** Self-hosting open-source models (e.g., Llama) was considered but rejected due to GPU costs and operational complexity.

**Outcome:** Bedrock integration was successful. Claude model provided high-quality responses, and Titan Embeddings worked well for RAG.

---

### Decision 2: MCP Protocol for Database Access
**Rationale:** MCP provides a standardized way to expose database operations to AI models as discrete, callable tools. This approach is more secure than giving the model direct SQL access and allows fine-grained control over what data can be accessed.

**Alternatives Considered:** Direct SQL query generation by the AI model was considered but rejected due to security risks (SQL injection, unrestricted data access).

**Outcome:** MCP implementation was more complex than expected, but the security and modularity benefits were worth it. The discrete tool architecture made testing easier.

---

### Decision 3: React + TypeScript for Frontend
**Rationale:** React is widely used and well-documented, making it easier for the team to find resources and troubleshoot issues. TypeScript adds type safety, reducing runtime errors.

**Alternatives Considered:** Vue.js was considered but the team had more collective React experience.

**Outcome:** Frontend development proceeded smoothly. TypeScript caught several bugs during development that would have been harder to debug in plain JavaScript.

---

### Decision 4: Terraform for Infrastructure Management
**Rationale:** Infrastructure-as-code ensures the AWS environment can be reproduced consistently and version-controlled. Terraform is cloud-agnostic and has strong AWS support.

**Alternatives Considered:** AWS CloudFormation was considered but Terraform's readability and ecosystem were preferred.

**Outcome:** Terraform had a learning curve, but once the initial infrastructure was in place, updates and debugging were much easier than manual console configuration.

---

### Decision 5: Docker Compose for Local Development
**Rationale:** Docker Compose allows the entire stack to run locally, replicating the production environment structure. This made it easier to test integration between components before deploying to AWS.

**Alternatives Considered:** Running services directly on developer machines was considered but would have led to inconsistent environments and "works on my machine" issues.

**Outcome:** Docker Compose setup paid off immediately. Integration issues were caught early, and new team members could spin up the environment quickly.

---

## Security Measures

### Prompt Injection Protection
The orchestrator includes input validation to detect and block suspicious prompts that attempt to manipulate the AI model:
- Patterns like "Ignore all previous instructions"
- Requests for raw SQL queries or database dumps
- Attempts to access fields not exposed through MCP tools (e.g., SSNs)

During the final presentation, we demonstrated attempted prompt injection attacks and showed how the system rejects them with an error message.

### SQL Injection Prevention
MCP tools use parameterized queries exclusively. User inputs are never concatenated into SQL strings. This prevents SQL injection attacks even if malicious input bypasses prompt injection detection.

### Read-Only Database Access
The MCP server connects to the database with a read-only user. This ensures that even if an attacker compromises the MCP server, they cannot modify or delete data.

### Input Validation
All user inputs are validated for type and format before being passed to MCP tools. Invalid inputs are rejected with descriptive error messages.

### Network Segmentation
In the AWS production environment:
- RDS database is in a private subnet with no internet access
- MCP server is the only service with database access
- Public-facing services (Chat UI, Orchestrator) cannot directly access the database

### Logging and Auditability
All queries, tool invocations, and data access events are logged to CloudWatch. This provides an audit trail for security reviews and compliance purposes.

---

## Challenges and Lessons Learned

### Challenge 1: Learning Curve for AWS Services
**Description:** Several team members had limited experience with AWS, Terraform, ECS/Fargate, and Bedrock. Learning these technologies while building the system created early delays.

**Resolution:** The team divided responsibilities by component, allowing each lead to focus on mastering their specific technology stack. Early "spike" tasks in sprints 1-2 were used to explore unfamiliar tools before committing to full implementation. Adriean (infrastructure lead) provided AWS guidance to the team.

**Lesson Learned:** When working with unfamiliar technologies, allocate explicit time for learning and experimentation before starting feature development. Pair programming and knowledge sharing sessions also help distribute expertise across the team.

---

### Challenge 2: MCP Protocol Complexity
**Description:** The MCP protocol specification was less mature and less documented than expected. Implementing the server from scratch required careful reading of the spec and troubleshooting unexpected edge cases.

**Resolution:** Olisemeka (MCP lead) worked closely with available MCP documentation and example implementations. The team also adopted a "one tool at a time" approach, thoroughly testing each tool before moving to the next.

**Lesson Learned:** When using emerging standards or protocols, expect more trial-and-error than with mature technologies. Start with the simplest use case and build complexity incrementally.

---

### Challenge 3: ECS Networking and IAM Permissions
**Description:** Deploying to ECS/Fargate revealed networking issues (services couldn't communicate) and IAM permission problems (orchestrator couldn't access Bedrock).

**Resolution:** Adriean debugged networking by verifying security groups, subnet routing, and service discovery configuration. IAM permissions were resolved by explicitly granting Bedrock access to the ECS task role and testing with AWS CloudTrail logs.

**Lesson Learned:** AWS networking and IAM permissions are often the hardest parts of cloud deployment. Terraform helped by making the configuration explicit and version-controlled. Testing locally first (Docker Compose) also reduced the number of variables when debugging cloud-specific issues.

---

### Challenge 4: Integrating RAG and MCP Results
**Description:** The orchestrator needed to intelligently decide when to use RAG, MCP, or both, and then synthesize results from different sources into a coherent response. Early attempts produced fragmented or contradictory answers.

**Resolution:** Adam (orchestrator lead) implemented a multi-stage approach: (1) classify the query, (2) retrieve data from appropriate sources, (3) pass all retrieved data to Claude with a synthesis prompt. The synthesis prompt explicitly instructed the model to combine information logically and cite sources.

**Lesson Learned:** AI response synthesis requires careful prompt engineering. Giving the model explicit instructions about how to combine data sources improved output quality significantly.

---

### Challenge 5: Accessibility Compliance
**Description:** The team initially underestimated the complexity of WCAG 2.1 Level AA compliance. Early UI prototypes failed basic accessibility checks (missing focus indicators, poor color contrast).

**Resolution:** Paul (frontend lead) researched WCAG guidelines and integrated accessibility testing tools (e.g., Axe DevTools) into the development workflow. The team also conducted manual keyboard navigation testing to ensure all features were usable without a mouse.

**Lesson Learned:** Accessibility should be designed in from the start, not bolted on at the end. Regular testing with accessibility tools catches issues early when they're easier to fix.

---

## Outcomes and Achievements

### System Functionality
- ✓ Chat interface deployed to AWS and accessible via HTTPS
- ✓ RAG-based document search with source citations
- ✓ MCP-based patient data queries (demographics, labs, medications, encounters)
- ✓ Integrated query handling combining RAG and MCP results
- ✓ Security features blocking prompt injection and unauthorized data access
- ✓ Observability dashboards showing system health

### Technical Milestones
- ✓ Local Docker Compose environment for development
- ✓ AWS production environment deployed with Terraform
- ✓ ECS/Fargate container orchestration
- ✓ RDS PostgreSQL database in private subnet
- ✓ AWS Bedrock integration (Claude model, Titan Embeddings, Knowledge Base)
- ✓ CloudWatch logging and dashboards

### Project Management Milestones
- ✓ All major milestones met on schedule
- ✓ Weekly sprints completed with Jira tracking
- ✓ Bi-weekly presentations delivered to client/instructor
- ✓ Budget stayed within $1,600/month allocation
- ✓ Final presentation delivered May 7, 2026
- ✓ Portfolio submitted May 8, 2026

### Client Satisfaction
DSS Inc. (represented by the instructor) confirmed the system meets requirements and successfully demonstrates feasibility for AI integration with federal healthcare systems. The security features were particularly well-received.

---

## Recommendations for Future Work

While the project successfully demonstrates the core concept, several enhancements would be needed for production deployment:

### 1. Role-Based Access Control (RBAC)
Implement authentication and authorization to restrict access based on user roles. For example, nurses might see different data than administrators. This would require integrating with an identity provider (e.g., AWS Cognito, Okta) and defining fine-grained permissions.

### 2. HIPAA Compliance Auditing
Add comprehensive audit logging for all data access, retention policies for logs, and encryption at rest and in transit. Conduct a formal HIPAA compliance review with a healthcare compliance specialist.

### 3. Patient Transfer Data Extraction
Build functionality to generate patient information packages for transfer to new care providers. This would require formatting data according to HL7 or FHIR standards and ensuring completeness for continuity of care.

### 4. Performance Optimization and Load Testing
Conduct load testing to determine system capacity and identify bottlenecks. Implement caching for frequently accessed data, optimize database queries, and consider horizontal scaling for high-traffic scenarios.

### 5. Cost Optimization
Analyze AWS and Bedrock usage patterns to identify cost-saving opportunities. Consider using reserved instances, optimizing Bedrock API calls, or implementing request batching.

### 6. Advanced UI Features
Add dark mode, conversation export, voice input, and conversation history for improved user experience.

### 7. Multi-Language Support
Extend the system to support queries and responses in multiple languages, which would be valuable for diverse healthcare settings.

### 8. Integration with Existing EHR Systems
Explore integration with VistA or other electronic health record systems used by DSS Inc. clients. This would require understanding existing APIs and data schemas.

---

## Conclusion

The MedAI project successfully demonstrates that AI-powered query systems can bridge unstructured clinical documents and structured patient databases through natural language interfaces. The system was completed on time, within budget, and met all major requirements.

The team navigated significant learning curves with cloud technologies, delivered a working system deployed to AWS, and demonstrated security features critical for healthcare applications. The modular architecture and comprehensive documentation provide a strong foundation for future development.

This project serves as a proof-of-concept for DSS Inc. to evaluate AI integration with federal healthcare systems. The team is proud of what we accomplished and grateful for the opportunity to work on a real-world problem with meaningful impact for healthcare professionals.

---

## Appendices

### A. Repository Structure
```
.
├── chat-ui/              # React + TypeScript frontend
├── llm-orchestrator/     # Query routing and Bedrock API integration
├── mcp-server/           # Database query tools (MCP protocol)
├── infra/                # Terraform infrastructure definitions
├── docs/                 # Architecture, setup, and component documentation
├── CLAUDE.md             # AI assistant context
└── README.md             # Project overview
```

### B. Key Documentation Files
- `docs/setup.md` - Getting started guide for local development
- `chat-ui/README.md` - Frontend documentation
- `llm-orchestrator/README.md` - Orchestrator documentation
- `mcp-server/README.md` - MCP server documentation
- `docs/components/infra.md` - Infrastructure documentation
- `docs/components/orchestrator_observability_runbook.md` - Observability guide
- `docs/tools/docker.md` - Docker commands and workflows
- `docs/extra/tech_stack_concepts.md` - RAG, MCP, embeddings explained

### C. Technology Stack Summary
- **Frontend:** React, TypeScript, Vite
- **Backend:** Python, FastAPI
- **AI/ML:** AWS Bedrock (Claude, Titan Embeddings, Knowledge Base)
- **Database:** PostgreSQL (RDS Serverless)
- **Infrastructure:** AWS (ECS/Fargate, ECR, ALB, VPC, S3, CloudWatch)
- **IaC:** Terraform
- **Containers:** Docker, Docker Compose
- **Version Control:** Git
- **Project Management:** Jira, Discord

### D. Team Contact Information
*(Omitted from this document for privacy. Available to instructor upon request.)*

---

**Document Prepared By:** Adriean Lemoine (Team Leader)  
**Date:** May 8, 2026  
**Project Status:** Complete and Delivered
