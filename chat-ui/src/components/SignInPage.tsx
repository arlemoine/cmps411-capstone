import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { signIn, getCurrentUser } from 'aws-amplify/auth';
import { Moon, Sun, ArrowRight, GraduationCap, FlaskConical } from 'lucide-react';
import logoDark from '../assets/medai-dark-logo.svg';
import logoLight from '../assets/medai-light-logo.svg';

interface SignInPageProps {
  theme: string;
  toggleTheme: () => void;
}

function SignInPage({ theme, toggleTheme }: SignInPageProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loginError, setLoginError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    getCurrentUser()
      .then(() => navigate('/chat', { replace: true }))
      .catch(() => {});
  }, [navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    if (!username.trim() || !password.trim()) {
      setLoginError('Please enter both username and password.');
      return;
    }
    setIsLoading(true);
    try {
      await signIn({
        username: username.trim(),
        password: password.trim()
      });
      // Fetch user attributes and store username
      const user = await getCurrentUser();
      localStorage.setItem('username', user.username || username.trim());
      navigate('/chat');
    } catch (error: any) {
      console.error('Login error:', error);
      if (error?.name === 'UserAlreadyAuthenticatedException' || error?.message?.includes('already')) {
        navigate('/chat');
        return;
      }
      setLoginError('Invalid username or password');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="bg-slate-50 text-slate-900 dark:bg-navy-950 dark:text-slate-50 min-h-screen flex flex-col transition-colors duration-200">
      <header className="w-full px-6 py-4 flex justify-end">
        <button onClick={toggleTheme} className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white transition-colors">
          {theme === 'dark' ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
        </button>
      </header>

      <main className="flex-grow flex items-center justify-center p-6 relative z-10">
        <div className="w-full max-w-sm">
          <div className="mb-8 text-center flex flex-col items-center">
            <img src={theme === 'dark' ? logoDark : logoLight} alt="MedAI" className="h-14 mb-4" />
            <h1 className="text-2xl font-semibold tracking-tight text-navy-900 dark:text-white">MedAI</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-2">Clinical Intelligence Platform</p>
          </div>

          <div className="bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 p-8 rounded-md shadow-lg shadow-slate-200/40 dark:shadow-none relative overflow-hidden">
            <div className="absolute top-0 left-0 w-full h-1 bg-teal-600"></div>

            <form onSubmit={handleSubmit} className="space-y-5">
              {loginError && (
                <div className="p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-sm text-red-600 dark:text-red-400 text-sm">
                  {loginError}
                </div>
              )}
              <div>
                <label htmlFor="username" className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Username</label>
                <input
                  id="username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Enter clinical ID"
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-navy-950 border border-slate-300 dark:border-navy-700 rounded-sm text-sm focus:outline-none focus:ring-1 focus:ring-teal-600 focus:border-teal-600 dark:focus:ring-teal-500 dark:focus:border-teal-500 transition-colors placeholder-slate-400 dark:placeholder-slate-500"
                  autoComplete='username'
                  required
                />
              </div>

              <div>
                <label htmlFor="password" className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Password</label>
                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-navy-950 border border-slate-300 dark:border-navy-700 rounded-sm text-sm focus:outline-none focus:ring-1 focus:ring-teal-600 focus:border-teal-600 dark:focus:ring-teal-500 dark:focus:border-teal-500 transition-colors placeholder-slate-400 dark:placeholder-slate-500"
                  autoComplete='current-password'
                  required
                />
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  className="w-full flex justify-center items-center gap-2 py-2.5 bg-navy-900 text-white dark:bg-white dark:text-navy-900 text-sm font-medium rounded-sm hover:bg-navy-800 dark:hover:bg-slate-100 transition-colors shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
                  disabled={isLoading}
                >
                  {isLoading ? 'Signing in...' : 'Sign in securely'} <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </form>

            <div className="mt-6 text-center border-t border-slate-100 dark:border-navy-800 pt-6">
              <a href="#" className="text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-300 transition-colors font-medium">Forgot your password?</a>
            </div>
          </div>

          <div className="mt-8 flex justify-center items-center gap-4 text-[10px] uppercase tracking-wider font-semibold text-slate-400 dark:text-slate-500">
            <span className="flex items-center gap-1.5"><GraduationCap className="w-3.5 h-3.5" /> Capstone Project</span>
            <span className="flex items-center gap-1.5"><FlaskConical className="w-3.5 h-3.5" /> Research Prototype</span>
          </div>
        </div>
      </main>
    </div>
  );
}

export default SignInPage;
