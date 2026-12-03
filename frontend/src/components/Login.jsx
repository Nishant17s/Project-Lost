import React, { useState } from 'react';
import { ShieldCheck, Lock, Mail, ArrowRight, UserPlus } from 'lucide-react';
import { API_BASE, setToken } from '../api';

const Login = ({ onLogin }) => {
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [fullName, setFullName] = useState('');
    const [isRegistering, setIsRegistering] = useState(false);
    const [error, setError] = useState(null);
    const [isLoading, setIsLoading] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setIsLoading(true);
        setError(null);

        const formData = new FormData();
        formData.append('email', email);
        formData.append('password', password);
        if (isRegistering && fullName) formData.append('full_name', fullName);

        try {
            const response = await fetch(
                `${API_BASE}/auth/${isRegistering ? 'register' : 'login'}`,
                { method: 'POST', body: formData }
            );
            const data = await response.json();

            if (!response.ok) {
                setError(data.detail || 'Authentication failed. Please try again.');
                setIsLoading(false);
                return;
            }

            setToken(data.access_token);
            onLogin();
        } catch (err) {
            setError('Could not reach the server. Is the backend running?');
            setIsLoading(false);
        }
    };

    const toggleMode = () => {
        setIsRegistering(!isRegistering);
        setError(null);
    };

    return (
        <div className="h-full w-full bg-gray-950 flex items-center justify-center p-4 font-sans text-white">
            <div className="w-full max-w-md bg-gray-900/50 backdrop-blur-xl border border-gray-800 rounded-2xl p-8 shadow-2xl relative overflow-hidden">
                {/* Background Glow */}
                <div className="absolute top-0 left-1/2 -translate-x-1/2 w-full h-1 bg-gradient-to-r from-transparent via-primary-500 to-transparent"></div>
                <div className="absolute -top-20 left-1/2 -translate-x-1/2 w-40 h-40 bg-primary-500/20 rounded-full blur-3xl"></div>

                <div className="relative z-10 flex flex-col items-center mb-8">
                    <div className="w-16 h-16 bg-primary-500/10 rounded-xl flex items-center justify-center mb-4 border border-primary-500/20">
                        <img src="/src/assets/logo.png" alt="Logo" className="w-10 h-10" />
                    </div>
                    <h1 className="text-2xl font-bold">{isRegistering ? 'Create Account' : 'Welcome Back'}</h1>
                    <p className="text-gray-400 text-sm mt-1">
                        {isRegistering
                            ? 'Register to start tracking your items'
                            : 'Sign in to access your security dashboard'}
                    </p>
                </div>

                <form onSubmit={handleSubmit} className="space-y-4 relative z-10">
                    {isRegistering && (
                        <div>
                            <label className="block text-sm text-gray-400 mb-1.5 ml-1">Full Name</label>
                            <input
                                type="text"
                                value={fullName}
                                onChange={(e) => setFullName(e.target.value)}
                                className="w-full bg-gray-800/50 border border-gray-700 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-primary-500 focus:ring-1 focus:ring-primary-500 transition-all"
                                placeholder="Jane Doe"
                            />
                        </div>
                    )}

                    <div>
                        <label className="block text-sm text-gray-400 mb-1.5 ml-1">Email Address</label>
                        <div className="relative">
                            <Mail className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" size={18} />
                            <input
                                type="email"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                className="w-full bg-gray-800/50 border border-gray-700 rounded-xl px-10 py-3 text-white focus:outline-none focus:border-primary-500 focus:ring-1 focus:ring-primary-500 transition-all"
                                placeholder="admin@security.com"
                                required
                            />
                        </div>
                    </div>

                    <div>
                        <label className="block text-sm text-gray-400 mb-1.5 ml-1">Password</label>
                        <div className="relative">
                            <Lock className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" size={18} />
                            <input
                                type="password"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                className="w-full bg-gray-800/50 border border-gray-700 rounded-xl px-10 py-3 text-white focus:outline-none focus:border-primary-500 focus:ring-1 focus:ring-primary-500 transition-all"
                                placeholder="••••••••"
                                required
                            />
                        </div>
                    </div>

                    {error && (
                        <div className="p-3 bg-red-500/10 border border-red-500/30 text-red-400 rounded-xl text-sm">
                            {error}
                        </div>
                    )}

                    <button
                        type="submit"
                        disabled={isLoading}
                        className="w-full bg-primary-600 hover:bg-primary-500 text-white font-medium py-3 rounded-xl transition-all transform hover:scale-[1.02] active:scale-[0.98] flex items-center justify-center gap-2 mt-2 disabled:opacity-70 disabled:cursor-not-allowed"
                    >
                        {isLoading ? (
                            <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                        ) : (
                            <>
                                {isRegistering ? 'Create Account' : 'Sign In'}
                                <ArrowRight size={18} />
                            </>
                        )}
                    </button>

                    <button
                        type="button"
                        onClick={toggleMode}
                        className="w-full text-sm text-gray-400 hover:text-primary-400 transition-colors flex items-center justify-center gap-1"
                    >
                        <UserPlus size={14} />
                        {isRegistering
                            ? 'Already have an account? Sign in'
                            : "Don't have an account? Register"}
                    </button>
                </form>

                <div className="mt-6 text-center">
                    <p className="text-xs text-gray-500">
                        Protected by <span className="text-primary-400 font-medium">LostItem AI Security</span>
                    </p>
                </div>
            </div>
        </div>
    );
};

export default Login;
