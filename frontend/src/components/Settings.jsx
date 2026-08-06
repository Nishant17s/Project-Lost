import React, { useState, useEffect } from 'react';
import { Save, Camera } from 'lucide-react';

const Settings = () => {
    const [cameraSource, setCameraSource] = useState('0'); // Default to webcam 0
    const [notifications, setNotifications] = useState(true);

    useEffect(() => {
        // Fetch current config
        fetch('http://localhost:8000/config/camera')
            .then(res => res.json())
            .then(data => {
                setCameraSource(String(data.source));
            })
            .catch(err => console.error("Failed to fetch camera config:", err));
    }, []);

    const handleSave = async () => {
        try {
            const formData = new FormData();
            formData.append('source', cameraSource);

            const response = await fetch('http://localhost:8000/config/camera', {
                method: 'POST',
                body: formData
            });

            if (response.ok) {
                alert('Settings saved! Camera source updated.');
            } else {
                alert('Failed to save settings.');
            }
        } catch (error) {
            console.error('Failed to save settings:', error);
            alert('Error saving settings.');
        }
    };

    return (
        <div className="bg-gray-900/50 backdrop-blur-sm rounded-xl border border-gray-800 p-6 h-full overflow-y-auto">
            <h2 className="text-2xl font-bold mb-6 flex items-center gap-2">
                <Save className="text-primary-400" />
                Settings
            </h2>

            <div className="space-y-6 max-w-xl">
                {/* Camera Settings */}
                <div className="bg-gray-800/50 p-4 rounded-lg border border-gray-700">
                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                        <Camera size={20} />
                        Camera Configuration
                    </h3>

                    <div className="space-y-4">
                        <div>
                            <label className="block text-sm text-gray-400 mb-1">Camera Source (ID or RTSP URL)</label>
                            <input
                                type="text"
                                value={cameraSource}
                                onChange={(e) => setCameraSource(e.target.value)}
                                className="w-full bg-gray-900 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-primary-500"
                                placeholder="0 or rtsp://admin:password@ip:port/stream"
                            />
                            <p className="text-xs text-gray-500 mt-1">
                                Use '0' for default webcam, or enter an RTSP URL for CCTV.
                            </p>
                        </div>
                    </div>
                </div>

                {/* Notification Settings */}
                <div className="bg-gray-800/50 p-4 rounded-lg border border-gray-700">
                    <h3 className="text-lg font-semibold mb-4">Notifications</h3>
                    <div className="flex items-center justify-between">
                        <span className="text-gray-300">Enable Lost Item Alerts</span>
                        <button
                            onClick={() => setNotifications(!notifications)}
                            className={`w-12 h-6 rounded-full transition-colors relative ${notifications ? 'bg-primary-600' : 'bg-gray-600'}`}
                        >
                            <div className={`absolute top-1 left-1 w-4 h-4 bg-white rounded-full transition-transform ${notifications ? 'translate-x-6' : ''}`} />
                        </button>
                    </div>
                </div>

                <button
                    onClick={handleSave}
                    className="bg-primary-600 hover:bg-primary-700 text-white px-6 py-2 rounded-lg font-medium transition-colors"
                >
                    Save Changes
                </button>
            </div>
        </div>
    );
};

export default Settings;
