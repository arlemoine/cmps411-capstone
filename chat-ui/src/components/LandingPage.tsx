import { useNavigate } from 'react-router-dom';
import { Moon, Sun, GraduationCap, FlaskConical } from 'lucide-react';
import logoDark from '../assets/medai-dark-logo.svg';
import logoLight from '../assets/medai-light-logo.svg';

interface LandingPageProps {
  theme: string;
  toggleTheme: () => void;
}

function LandingPage({ theme, toggleTheme }: LandingPageProps) {
  const navigate = useNavigate();

  return (
    <div className="bg-slate-50 text-slate-900 dark:bg-navy-950 dark:text-slate-50 min-h-screen flex flex-col transition-colors duration-200 relative">
      <div className="absolute inset-0 z-0 opacity-[0.03] dark:opacity-[0.05] pointer-events-none" style={{ backgroundImage: 'radial-gradient(#000 1px, transparent 1px)', backgroundSize: '24px 24px' }}></div>

      <header className="w-full px-6 py-4 flex justify-between items-center border-b border-slate-200 dark:border-navy-800 relative z-10 bg-white/80 dark:bg-navy-950/80 backdrop-blur-sm">
        <div className="flex items-center gap-2">
          <img src={theme === 'dark' ? logoDark : logoLight} alt="MedAI" className="h-8" />
        </div>
        <div className="flex items-center gap-6">
          <button onClick={toggleTheme} className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white transition-colors">
            {theme === 'dark' ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
          </button>
          <button onClick={() => navigate('/login')} className="text-sm font-medium hover:text-teal-700 dark:hover:text-teal-400 transition-colors">
            Sign in
          </button>
        </div>
      </header>

      <main className="flex-grow flex flex-col justify-center max-w-5xl mx-auto px-6 py-24 w-full relative z-10">
        <div className="max-w-3xl mb-24">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-200/50 dark:bg-navy-800 text-xs font-medium text-slate-700 dark:text-slate-300 mb-6 border border-slate-200 dark:border-navy-700">
            <span className="w-2 h-2 rounded-full bg-teal-500 animate-pulse"></span> v2.4 Platform Update
          </div>
          <h1 className="text-4xl md:text-5xl font-medium tracking-tight leading-tight mb-6 text-navy-900 dark:text-white">
            Query patient records and clinical documents through a unified interface.
          </h1>
          <p className="text-lg text-slate-600 dark:text-slate-400 mb-10 max-w-2xl leading-relaxed">
            A secure clinical assistant integrating Retrieval-Augmented Generation for unstructured medical notes and structured Model Context Protocol queries for precise database extraction.
          </p>
          <div className="flex items-center gap-6">
            <button onClick={() => navigate('/login')} className="inline-flex items-center justify-center px-6 py-2.5 bg-navy-900 text-white dark:bg-white dark:text-navy-900 text-sm font-medium hover:bg-navy-800 dark:hover:bg-slate-100 transition-colors rounded-sm shadow-sm">
              Sign in to Workspace
            </button>
            <div className="flex items-center gap-4 text-xs font-medium text-slate-500 dark:text-slate-400">
              <span className="flex items-center gap-1.5"><GraduationCap className="w-4 h-4" /> Capstone Project</span>
              <span className="flex items-center gap-1.5"><FlaskConical className="w-4 h-4" /> Research Prototype</span>
            </div>
          </div>
        </div>

        <div className="grid md:grid-cols-3 gap-8 border-t border-slate-200 dark:border-navy-800 pt-16">
          <div className="bg-white dark:bg-navy-900 p-6 rounded-md border border-slate-200 dark:border-navy-800 shadow-sm hover:shadow-md transition-shadow">
            <div className="w-10 h-10 bg-slate-50 dark:bg-navy-950 border border-slate-100 dark:border-navy-800 flex items-center justify-center rounded-sm mb-5 text-teal-600 dark:text-teal-500">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path>
              </svg>
            </div>
            <h3 className="text-sm font-semibold tracking-wide uppercase text-slate-900 dark:text-slate-200 mb-3">Document Retrieval</h3>
            <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
              Extract relevant clinical context seamlessly from unstructured discharge summaries, operative reports, and progress notes.
            </p>
          </div>
          <div className="bg-white dark:bg-navy-900 p-6 rounded-md border border-slate-200 dark:border-navy-800 shadow-sm hover:shadow-md transition-shadow">
            <div className="w-10 h-10 bg-slate-50 dark:bg-navy-950 border border-slate-100 dark:border-navy-800 flex items-center justify-center rounded-sm mb-5 text-teal-600 dark:text-teal-500">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4"></path>
              </svg>
            </div>
            <h3 className="text-sm font-semibold tracking-wide uppercase text-slate-900 dark:text-slate-200 mb-3">Database Extraction</h3>
            <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
              Securely interface with established EHR databases to retrieve and structure patient vitals, medications, and lab results.
            </p>
          </div>
          <div className="bg-white dark:bg-navy-900 p-6 rounded-md border border-slate-200 dark:border-navy-800 shadow-sm hover:shadow-md transition-shadow">
            <div className="w-10 h-10 bg-slate-50 dark:bg-navy-950 border border-slate-100 dark:border-navy-800 flex items-center justify-center rounded-sm mb-5 text-teal-600 dark:text-teal-500">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1"></path>
              </svg>
            </div>
            <h3 className="text-sm font-semibold tracking-wide uppercase text-slate-900 dark:text-slate-200 mb-3">Evidence Grounding</h3>
            <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
              Every generated assertion is accompanied by inline citations linking directly to the source document or data point.
            </p>
          </div>
        </div>
      </main>

      <footer className="w-full px-6 py-6 border-t border-slate-200 dark:border-navy-800 text-xs text-slate-500 dark:text-slate-500 flex justify-between">
        <span>MedAI</span>
      </footer>
    </div>
  );
}

export default LandingPage;
