# MedAI User Manual
## Healthcare AI Query System

**Version:** 1.0  
**Date:** May 11, 2026  

---

## Table of Contents

1. Introduction
2. System Requirements
3. Getting Started
4. Using the Chat Interface
5. Understanding System Responses
6. Managing Conversations
7. Troubleshooting

---

## 1. Introduction

### What is MedAI?

MedAI is an AI-powered healthcare information system that helps you find answers by automatically searching both clinical documents and patient databases. Instead of manually looking through multiple sources, you ask a question in plain English and get a complete answer that combines information from both places.

### What You Can Do With MedAI

- Ask questions about clinical guidelines, treatment protocols, and medical research
- Query patient data like demographics, lab results, medications, and encounter history
- Get answers that automatically combine document-based knowledge with database records
- Access the system through an accessible web interface that works with screen readers

---

## 2. System Requirements

### Web Browser

Any modern browser works:
- Google Chrome (version 90+)
- Mozilla Firefox (version 88+)
- Microsoft Edge (version 90+)
- Safari (version 14+)

### Internet Connection

Required to access the cloud-hosted system.

### Accessibility Support

The interface fully supports:
- Screen readers (JAWS, NVDA, VoiceOver)
- Keyboard-only navigation
- High-contrast display modes

---

## 3. Getting Started

### Accessing MedAI

Open your web browser and navigate to the MedAI URL provided by your IT department.

![MedAI Landing Page](img/screenshot01.png)

When you first access MedAI, you'll see a landing page with a "Sign In to Workspace" button. Click this button to proceed to the login page.

### Logging In

After clicking "Sign In to Workspace", you'll be directed to the authentication page where you'll enter your credentials.

![Login Page](img/screenshot02.png)

Enter your username and password provided by your system administrator, then click the sign-in button to access the chat interface.

### Interface Overview

Once logged in, you'll see the main chat interface:

![MedAI Chat Interface](img/screenshot03.png)

The interface includes:

1. **+ New query** button (top left) - Start a new conversation
2. **Recent Queries** sidebar (left) - Shows your conversation history with AI-generated titles
3. **Theme Toggle** (top left) - Switch between light and dark mode for your preference
4. **Chat Area** (center) - Where your conversation and responses appear
5. **Input Box** (bottom) - Where you type your questions
6. **Submit Button** - Send your query (or press Enter)

The system automatically generates descriptive titles for each conversation based on your initial query, making it easy to find and return to previous conversations.

**Note:** The screenshot shows dark mode. You can toggle to light mode using the button in the top left corner.

### Switching to Light Mode

Click the theme toggle in the top left to switch between dark and light modes:

![Light Mode Interface](img/screenshot11.png)

The interface adapts to your preference while maintaining all functionality and accessibility features.

---

## 4. Using the Chat Interface

### Starting a New Conversation

Click the **+ New query** button at the top of the Recent Queries sidebar to start a fresh conversation. This keeps your queries organized and maintains separate conversation contexts. Each conversation will appear in the Recent Queries list with an AI-generated title based on your first question.

### Using Prompt Templates

Type `/` in the chat input box to open the prompt templates menu:

![Prompt Templates](img/screenshot08.png)

The system provides quick-access templates for common queries. Select a template to automatically populate the input box with a pre-formatted question.

### Patient Search with @ Mentions

When querying patient data, you can use `@` to search for patients by name:

![Patient Search](img/screenshot09.png)

Type `@` followed by the patient's name, and the system will show a dropdown list of matching patients. This ensures you're querying the correct patient record without needing to remember exact patient IDs.

### Asking Questions

MedAI understands natural language. You can type questions directly or use the `/` and `@` shortcuts for convenience.

**Examples of Good Questions:**

```
What are the current CDC guidelines for antibiotic prescribing?
Show me the latest vitals for David Banks
What medications is patient John Smith currently taking?
What's the recommended dosage for metformin in diabetic patients?
```

### Query Types the System Handles

**Document-Based Questions (RAG)**  
Answered using clinical documents, guidelines, and research papers:
- Treatment protocols
- Clinical guidelines
- Drug information
- Best practices
- Research findings

**Database Questions (MCP)**  
Answered using structured patient data:
- Patient demographics
- Lab results
- Medication lists
- Encounter history
- Vital signs

**Combined Questions**  
Answered using both sources:
- "Show me recent A1C results for diabetic patients and the current treatment guidelines"
- "What medications is patient 12345 taking and are any contraindicated based on latest research?"

### Your First Query

Try a simple question to get familiar with the system. In the input box, type a question about clinical guidelines or protocols:

```
What tests should we do for patients with diabetes?
```

Press Enter or click the submit button. The system will:
1. Analyze your question
2. Search clinical documents (RAG)
3. Generate a response based on the retrieved information

You'll see the response appear in the chat area:

![Query and Response - Part 1](img/screenshot04.png)

The response may be detailed and require scrolling:

![Query and Response - Part 2](img/screenshot05.png)

At the bottom of each AI response, you'll see a collapsible **Sources** section. This shows which documents the AI used to generate its answer, ensuring transparency and allowing you to verify the information isn't hallucinated.

### Keyboard Navigation

The interface is fully accessible via keyboard:

- **Tab** - Move between interface elements
- **Enter** - Submit query when focus is in input box
- **Shift + Tab** - Move backward through elements
- **Arrow Keys** - Navigate within text input

All interactive elements have visible focus indicators (colored borders) so you can see where you are.

---

## 5. Understanding System Responses

### Verifying Sources

Click on the **Sources** dropdown to expand the list of documents that were referenced:

![Expanded Sources](img/screenshot06.png)

Each source document is clickable, allowing you to examine the full original document that the AI used for its response.

### Reading Source Documents

Click on any source document to open a markdown viewer that displays the complete file:

![Source Document Viewer](img/screenshot07.png)

This allows you to verify the context and accuracy of the AI's response by reviewing the original source material. The document viewer renders markdown formatting for easy reading.

### Database Query Results

When you query patient data, the system formats the results in an easy-to-read structure:

![Database Query Results](img/screenshot10.png)

Database queries also include a **Sources** dropdown showing which MCP tools were invoked to retrieve the data. This provides transparency about where the patient information came from (demographics table, vitals table, labs table, etc.).

### Response Time

Most queries complete within 5-10 seconds. Complex questions that require searching many documents or database records may take up to 15 seconds. You'll see a loading indicator while the system processes your query.

---

## 6. Managing Conversations

### Returning to Previous Conversations

Click on any conversation in the Recent Queries sidebar to return to it and view the full history.

### Deleting a Conversation

To delete a conversation, hover over it in the Recent Queries sidebar to reveal a red trash icon:

![Delete Chat Option](img/screenshot12.png)

Click the trash icon to permanently delete the conversation:

![After Deleting Chat](img/screenshot13.png)

The conversation will be removed from your history, and you'll be presented with a blank chat window to start a new query.

### Logging Out

When you're finished using MedAI, click the logout button at the bottom left corner of the interface:

![Logout Button](img/screenshot14.png)

After logging out, you'll be returned to the landing page:

![After Logout](img/screenshot15.png)

You'll need to sign in again to access the chat interface.

---

## 7. Troubleshooting

### The Chat Interface Won't Load

**Check your internet connection:**  
Make sure you're online. Try accessing another website.

**Try a different browser:**  
If the page won't load in Chrome, try Firefox or Edge.

**Clear browser cache:**  
Sometimes cached resources cause issues. Clear cache and reload.

**Check the URL:**  
Make sure you're using the correct URL provided by your IT department.

### Queries Are Taking Too Long

**Normal query time:** 5-10 seconds  
**Complex query time:** Up to 15 seconds

If queries consistently take longer than 20 seconds, there may be a system issue. Contact your IT support.

### Common Error Messages

**"Service Unavailable"**  
One or more backend services are down. This is usually temporary. Wait a minute and try again. If it persists, contact support.

**"Invalid Query Format"**  
Your question couldn't be parsed. Try rephrasing more clearly.

**"No Results Found"**  
The system searched both documents and the database but found nothing matching your query. Try broader search terms.

### Getting Help

Contact your organization's IT help desk with:
- The exact error message you received
- What you were trying to do when the error occurred
- Your browser and operating system
- Screenshots if possible

---

## Accessibility Features

MedAI meets WCAG 2.1 Level AA standards:

**Keyboard Navigation:**  
All features accessible without a mouse

**Screen Reader Support:**  
Proper ARIA labels, semantic HTML, announced state changes

**Visual Accessibility:**  
- Color contrast ratios meet 4.5:1 minimum
- Text resizable up to 200% without loss of functionality
- Visible focus indicators on all interactive elements
- No information conveyed by color alone

**Assistive Technology Compatibility:**  
Tested with JAWS, NVDA, and VoiceOver

---

## Document Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | May 11, 2026 | Initial release |
