import React, { useState } from 'react';
import LiveFeed from './LiveFeed';
import ChatInterface from './ChatInterface';
import Settings from './Settings';
import Alerts from './Alerts';
import RegisterItem from './RegisterItem';
import { LayoutDashboard, Settings as SettingsIcon, Bell, PlusCircle, LogOut } from 'lucide-react';

const Dashboard = ({ onLogout, userEmail }) => {
    const [activeView, setActiveView] = useState('dashboard');

    const renderContent = () => {
        switch (activeView) {
            case 'settings':
                return <Settings />;
            case 'alerts':
                return <Alerts />;
            case 'register':
                return <RegisterItem />;
            default:
                return (
                    <div className="flex-1 grid grid-cols-3 gap-6 min-h-0">
                        {/* Live Feed Area (Takes up 2/3 width) */}
                        <div className="col-span-2 h-full">
                            <LiveFeed />
                        </div>

                        {/* Right Panel: Chat & Info (Takes up 1/3 width) */}
                        <div className="col-span-1 h-full flex flex-col gap-6">
                            <div className="flex-1 min-h-0">
                                <ChatInterface />
                            </div>

                            {/* Recent Alerts (Mockup) */}
                            <div className="h-1/3 bg-gray-900/50 backdrop-blur-sm rounded-xl border border-gray-800 p-4 overflow-y-auto">
                                <h3 className="font-bold mb-3 text-gray-300">Recent Activity</h3>
                                <div className="space-y-3">
                                    <div className="flex gap-3 items-start p-3 bg-gray-800/50 rounded-lg border border-gray-700/50">
                                        <div className="w-2 h-2 mt-2 bg-primary-500 rounded-full"></div>
                                        <div>
                                            <p className="text-sm font-medium">System Started</p>
                                            <p className="text-xs text-gray-500">Just now</p>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                );
        }
    };

    return (
        <div className="flex h-full bg-gray-950 text-white overflow-hidden font-sans">
            {/* Sidebar */}
            <aside className="w-64 bg-gray-900 border-r border-gray-800 flex flex-col">
                <div className="p-6 border-b border-gray-800 flex items-center gap-3">
                    <img src="/src/assets/logo.png" alt="Logo" className="w-8 h-8" />
                    <h1 className="text-2xl font-bold text-primary-500">
                        LostItem AI
                    </h1>
                </div>

                <nav className="flex-1 p-4 space-y-2">
                    <button
                        onClick={() => setActiveView('dashboard')}
                        className={`flex items-center gap-3 w-full px-4 py-3 rounded-lg transition-colors ${activeView === 'dashboard' ? 'bg-primary-500/10 text-primary-400 border border-primary-500/20' : 'text-gray-400 hover:bg-gray-800'}`}
                    >
                        <LayoutDashboard size={20} />
                        Dashboard
                    </button>
                    <button
                        onClick={() => setActiveView('register')}
                        className={`flex items-center gap-3 w-full px-4 py-3 rounded-lg transition-colors ${activeView === 'register' ? 'bg-primary-500/10 text-primary-400 border border-primary-500/20' : 'text-gray-400 hover:bg-gray-800'}`}
                    >
                        <PlusCircle size={20} />
                        Register Item
                    </button>
                    <button
                        onClick={() => setActiveView('alerts')}
                        className={`flex items-center gap-3 w-full px-4 py-3 rounded-lg transition-colors ${activeView === 'alerts' ? 'bg-primary-500/10 text-primary-400 border border-primary-500/20' : 'text-gray-400 hover:bg-gray-800'}`}
                    >
                        <Bell size={20} />
                        Alerts
                    </button>
                    <button
                        onClick={() => setActiveView('settings')}
                        className={`flex items-center gap-3 w-full px-4 py-3 rounded-lg transition-colors ${activeView === 'settings' ? 'bg-primary-500/10 text-primary-400 border border-primary-500/20' : 'text-gray-400 hover:bg-gray-800'}`}
                    >
                        <SettingsIcon size={20} />
                        Settings
                    </button>

                    <div className="pt-4 mt-4 border-t border-gray-800">
                        <button
                            onClick={onLogout}
                            className="flex items-center gap-3 w-full px-4 py-3 text-red-400 hover:bg-red-500/10 rounded-lg transition-colors"
                        >
                            <LogOut size={20} />
                            Logout
                        </button>
                    </div>
                </nav>

                <div className="p-4 border-t border-gray-800">
                    <div className="bg-gray-800 rounded-lg p-4">
                        <p className="text-xs text-gray-400 mb-2">Signed in as</p>
                        <p className="text-sm text-gray-200 truncate mb-3">{userEmail || 'Unknown user'}</p>
                        <div className="flex items-center gap-2 text-sm text-primary-400">
                            <div className="w-2 h-2 bg-primary-500 rounded-full animate-pulse"></div>
                            Online & Monitoring
                        </div>
                    </div>
                </div>
            </aside>

            {/* Main Content */}
            <main className="flex-1 flex flex-col p-6 gap-6 overflow-hidden">
                {/* Top Bar */}
                <header className="flex justify-between items-center">
                    <div>
                        <h2 className="text-2xl font-bold capitalize">{activeView === 'dashboard' ? 'Live Monitoring' : activeView.replace('-', ' ')}</h2>
                        <p className="text-gray-400">
                            {activeView === 'dashboard' && 'Real-time object detection and tracking'}
                            {activeView === 'register' && 'Add new items to the tracking database'}
                            {activeView === 'settings' && 'Configure system preferences'}
                            {activeView === 'alerts' && 'View system notifications and alerts'}
                        </p>
                    </div>
                </header>

                {renderContent()}
            </main>
        </div>
    );
};

export default Dashboard;
