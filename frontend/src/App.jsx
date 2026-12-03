import React, { useEffect, useState } from 'react';
import Dashboard from './components/Dashboard';
import Login from './components/Login';
import { apiFetch, getToken, clearToken } from './api';

function App() {
    const [isAuthenticated, setIsAuthenticated] = useState(!!getToken());
    const [userEmail, setUserEmail] = useState(null);

    // Validate the stored token on load
    useEffect(() => {
        if (!getToken()) return;
        apiFetch('/auth/me')
            .then((res) => (res.ok ? res.json() : Promise.reject()))
            .then((user) => {
                setUserEmail(user.email);
                setIsAuthenticated(true);
            })
            .catch(() => {
                clearToken();
                setIsAuthenticated(false);
            });
    }, []);

    const handleLogin = () => {
        setIsAuthenticated(true);
    };

    const handleLogout = () => {
        clearToken();
        setIsAuthenticated(false);
        setUserEmail(null);
    };

    return (
        <>
            {isAuthenticated ? (
                <Dashboard onLogout={handleLogout} userEmail={userEmail} />
            ) : (
                <Login onLogin={handleLogin} />
            )}
        </>
    );
}

export default App;
