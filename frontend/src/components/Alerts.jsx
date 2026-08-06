import React from 'react';
import { Bell, AlertTriangle, CheckCircle } from 'lucide-react';

const Alerts = () => {
    // Mock data - in real app, fetch from backend or context
    const alerts = [
        { id: 1, type: 'warning', message: 'Wallet missing for 5 minutes', time: '2 mins ago' },
        { id: 2, type: 'info', message: 'Keys detected on table', time: '10 mins ago' },
        { id: 3, type: 'success', message: 'System started successfully', time: '1 hour ago' },
    ];

    return (
        <div className="bg-gray-900/50 backdrop-blur-sm rounded-xl border border-gray-800 p-6 h-full overflow-y-auto">
            <h2 className="text-2xl font-bold mb-6 flex items-center gap-2">
                <Bell className="text-primary-400" />
                System Alerts
            </h2>

            <div className="space-y-4">
                {alerts.map(alert => (
                    <div key={alert.id} className="flex items-start gap-4 p-4 bg-gray-800/50 rounded-lg border border-gray-700">
                        <div className="mt-1">
                            {alert.type === 'warning' && <AlertTriangle className="text-yellow-500" size={20} />}
                            {alert.type === 'success' && <CheckCircle className="text-green-500" size={20} />}
                            {alert.type === 'info' && <Bell className="text-primary-400" size={20} />}
                        </div>
                        <div className="flex-1">
                            <p className="text-gray-200 font-medium">{alert.message}</p>
                            <p className="text-xs text-gray-500 mt-1">{alert.time}</p>
                        </div>
                    </div>
                ))}

                {alerts.length === 0 && (
                    <div className="text-center text-gray-500 py-10">
                        No alerts to display.
                    </div>
                )}
            </div>
        </div>
    );
};

export default Alerts;
