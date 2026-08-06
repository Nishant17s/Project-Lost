import React, { useEffect, useRef, useState } from 'react';
import { Camera, AlertTriangle, Settings, RefreshCw } from 'lucide-react';

const LiveFeed = () => {
    const [detections, setDetections] = useState([]);
    const [isConnected, setIsConnected] = useState(false);
    const [cameraSource, setCameraSource] = useState('webcam'); // 'webcam' or 'ip'
    const [ipUrl, setIpUrl] = useState('');
    const [showSettings, setShowSettings] = useState(false);
    const wsRef = useRef(null);

    useEffect(() => {
        // Fetch current config
        fetch('http://localhost:8000/config/camera')
            .then(res => res.json())
            .then(data => {
                const source = data.source;
                if (source === 0 || source === '0') {
                    setCameraSource('webcam');
                } else {
                    setCameraSource('ip');
                    setIpUrl(source);
                }
            })
            .catch(err => console.error("Failed to fetch camera config:", err));

        connectWebSocket();

        return () => {
            if (wsRef.current) {
                wsRef.current.close();
            }
        };
    }, []);

    const connectWebSocket = () => {
        if (wsRef.current) {
            wsRef.current.close();
        }

        const ws = new WebSocket('ws://localhost:8000/ws');
        wsRef.current = ws;

        ws.onopen = () => {
            console.log('Connected to WebSocket');
            setIsConnected(true);
            ws.send('start_stream');
        };

        ws.onmessage = (event) => {
            try {
                const message = JSON.parse(event.data);
                if (message.type === 'frame') {
                    // Update video feed with base64 image
                    const img = document.getElementById('live-video-feed');
                    if (img) {
                        img.src = `data:image/jpeg;base64,${message.image}`;
                    }
                    // If detections are also sent with the frame, update them
                    if (message.data) {
                        setDetections(message.data);
                    }
                } else if (message.type === 'detections') {
                    setDetections(message.data);
                } else if (message.type === 'alert') {
                    console.warn("ALERT:", message.data);
                } else if (message.type === 'error') {
                    console.error("Server Error:", message.message);
                    // Maybe show a toast or alert to user
                }
            } catch (e) {
                console.error("Error parsing WebSocket message:", e);
            }
        };

        ws.onclose = () => {
            console.log('Disconnected from WebSocket');
            setIsConnected(false);
        };
    };

    const handleSourceChange = async (source) => {
        setCameraSource(source);
        let configValue = '0'; // Default webcam

        if (source === 'ip') {
            if (!ipUrl) return; // Don't switch if empty
            configValue = ipUrl;
        }

        try {
            const formData = new FormData();
            formData.append('source', configValue);

            await fetch('http://localhost:8000/config/camera', {
                method: 'POST',
                body: formData
            });

            // Reconnect to restart stream with new source
            connectWebSocket();
        } catch (error) {
            console.error("Failed to update camera source:", error);
        }
    };

    const handleIpSubmit = (e) => {
        e.preventDefault();
        handleSourceChange('ip');
    };

    return (
        <div className="h-full flex flex-col bg-gray-900/50 backdrop-blur-sm rounded-xl border border-gray-800 overflow-hidden">
            <div className="p-4 border-b border-gray-800 flex justify-between items-center">
                <div className="flex items-center gap-2">
                    <div className={`w-3 h-3 rounded-full ${isConnected ? 'bg-primary-500 animate-pulse' : 'bg-red-500'}`}></div>
                    <h2 className="font-bold text-lg">Live Monitoring</h2>
                </div>

                <div className="flex items-center gap-4">
                    <div className="text-xs text-gray-400 font-mono">
                        {detections.length} Objects Detected
                    </div>
                    <button
                        onClick={() => setShowSettings(!showSettings)}
                        className="p-2 hover:bg-gray-800 rounded-lg transition-colors"
                        title="Camera Settings"
                    >
                        <Settings size={20} className="text-gray-400" />
                    </button>
                </div>
            </div>

            {/* Settings Panel */}
            {showSettings && (
                <div className="bg-gray-800/80 border-b border-gray-700 p-4">
                    <h3 className="text-sm font-semibold text-gray-300 mb-3">Camera Source</h3>
                    <div className="flex flex-col gap-3">
                        <div className="flex gap-4">
                            <label className="flex items-center gap-2 cursor-pointer">
                                <input
                                    type="radio"
                                    name="source"
                                    checked={cameraSource === 'webcam'}
                                    onChange={() => handleSourceChange('webcam')}
                                    className="text-primary-500 focus:ring-primary-500"
                                />
                                <span className="text-sm text-gray-300">USB Webcam</span>
                            </label>
                            <label className="flex items-center gap-2 cursor-pointer">
                                <input
                                    type="radio"
                                    name="source"
                                    checked={cameraSource === 'ip'}
                                    onChange={() => setCameraSource('ip')} // Just select UI, apply on URL submit
                                    className="text-primary-500 focus:ring-primary-500"
                                />
                                <span className="text-sm text-gray-300">IP Camera</span>
                            </label>
                        </div>

                        {cameraSource === 'ip' && (
                            <form onSubmit={handleIpSubmit} className="flex gap-2">
                                <input
                                    type="text"
                                    value={ipUrl}
                                    onChange={(e) => setIpUrl(e.target.value)}
                                    placeholder="Enter RTSP or HTTP URL (e.g., rtsp://...)"
                                    className="flex-1 bg-gray-900 border border-gray-600 rounded px-3 py-1 text-sm text-white focus:border-primary-500 focus:outline-none"
                                />
                                <button
                                    type="submit"
                                    className="bg-primary-600 hover:bg-primary-700 text-white px-3 py-1 rounded text-sm flex items-center gap-1"
                                >
                                    <RefreshCw size={14} />
                                    Connect
                                </button>
                            </form>
                        )}
                    </div>
                </div>
            )}

            <div className="flex-1 relative bg-black flex items-center justify-center overflow-hidden">
                {/* Video Feed */}
                <img
                    id="live-video-feed"
                    alt="Live Stream"
                    className="w-full h-full object-contain"
                    style={{ display: isConnected ? 'block' : 'none' }}
                />

                {!isConnected && (
                    <div className="text-gray-500 flex flex-col items-center">
                        <Camera size={48} className="mb-2" />
                        <p>Connecting to camera feed...</p>
                    </div>
                )}

                {/* Overlay Detections */}
                <div className="absolute top-4 left-4 space-y-1">
                    {detections.map((det, idx) => (
                        <div key={idx} className="text-xs bg-black/50 text-white px-2 py-1 rounded backdrop-blur-md border border-white/10">
                            {det.label} {(det.confidence * 100).toFixed(0)}%
                        </div>
                    ))}
                </div>
            </div>
        </div>
    );
};

export default LiveFeed;
