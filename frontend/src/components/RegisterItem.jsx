import React, { useState, useEffect, useRef } from 'react';
import { Upload, Plus, Image as ImageIcon, Camera, X, Trash2 } from 'lucide-react';
import { apiFetch, fullUrl } from '../api';

const RegisterItem = () => {
    const [items, setItems] = useState([]);
    const [name, setName] = useState('');
    const [file, setFile] = useState(null);
    const [preview, setPreview] = useState(null);
    const [status, setStatus] = useState(null);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [showCamera, setShowCamera] = useState(false);
    const videoRef = useRef(null);
    const canvasRef = useRef(null);

    useEffect(() => {
        fetchItems();
    }, []);

    useEffect(() => {
        if (showCamera) {
            startCamera();
        } else {
            stopCamera();
        }
    }, [showCamera]);

    const startCamera = async () => {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ video: true });
            if (videoRef.current) {
                videoRef.current.srcObject = stream;
            }
        } catch (err) {
            console.error("Error accessing camera:", err);
            setStatus('error');
        }
    };

    const stopCamera = () => {
        if (videoRef.current && videoRef.current.srcObject) {
            const tracks = videoRef.current.srcObject.getTracks();
            tracks.forEach(track => track.stop());
            videoRef.current.srcObject = null;
        }
    };

    const capturePhoto = () => {
        if (videoRef.current && canvasRef.current) {
            const video = videoRef.current;
            const canvas = canvasRef.current;

            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;

            const context = canvas.getContext('2d');
            context.drawImage(video, 0, 0, canvas.width, canvas.height);

            canvas.toBlob((blob) => {
                const capturedFile = new File([blob], "captured_image.jpg", { type: "image/jpeg" });
                setFile(capturedFile);
                setPreview(URL.createObjectURL(blob));
                setShowCamera(false);
            }, 'image/jpeg');
        }
    };

    const fetchItems = async () => {
        try {
            const response = await apiFetch('/items/');
            if (response.ok) {
                const data = await response.json();
                setItems(data);
            }
        } catch (error) {
            console.error('Failed to fetch items:', error);
        }
    };

    const handleFileChange = (e) => {
        const selectedFile = e.target.files[0];
        if (selectedFile) {
            setFile(selectedFile);
            const reader = new FileReader();
            reader.onloadend = () => {
                setPreview(reader.result);
            };
            reader.readAsDataURL(selectedFile);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!name || !file) return;

        setIsSubmitting(true);
        setStatus(null);

        try {
            const formData = new FormData();
            formData.append('name', name);
            formData.append('file', file);

            const response = await apiFetch('/register_item/', {
                method: 'POST',
                body: formData,
            });

            if (response.ok) {
                setStatus('success');
                setName('');
                setFile(null);
                setPreview(null);
                fetchItems(); // Refresh list
            } else {
                const data = await response.json().catch(() => ({}));
                setStatus({ type: 'error', message: data.detail || 'Registration failed.' });
            }
        } catch (error) {
            setStatus({ type: 'error', message: 'Network error. Is the backend running?' });
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleDelete = async (id, e) => {
        e.preventDefault();
        e.stopPropagation();

        if (!window.confirm("Are you sure you want to delete this item?")) return;

        try {
            const response = await apiFetch(`/items/${id}`, { method: 'DELETE' });

            if (response.ok) {
                fetchItems();
            } else {
                console.error('Failed to delete item');
            }
        } catch (error) {
            console.error('Error deleting item:', error);
        }
    };

    return (
        <div className="bg-gray-900/50 backdrop-blur-sm rounded-xl border border-gray-800 p-6 h-full overflow-y-auto">
            <h2 className="text-2xl font-bold mb-6 flex items-center gap-2">
                <Plus className="text-primary-400" />
                Register New Item
            </h2>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                {/* Registration Form */}
                {/* Registration Form */}
                <form onSubmit={handleSubmit} className="space-y-6">
                    <div>
                        <label className="block text-sm text-gray-300 font-medium mb-2">Item Name</label>
                        <input
                            type="text"
                            value={name}
                            onChange={(e) => setName(e.target.value)}
                            className="w-full bg-gray-800 border border-gray-700 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-primary-500 focus:ring-1 focus:ring-primary-500 transition-all placeholder-gray-500"
                            placeholder="e.g., My Wallet"
                            required
                        />
                    </div>

                    <div>
                        <label className="block text-sm text-gray-300 font-medium mb-2">Reference Image</label>

                        {showCamera ? (
                            <div className="relative border-2 border-primary-500 rounded-xl overflow-hidden bg-black aspect-video flex flex-col items-center justify-center shadow-lg">
                                <video ref={videoRef} autoPlay playsInline className="absolute inset-0 w-full h-full object-cover" />
                                <canvas ref={canvasRef} className="hidden" />

                                <div className="absolute bottom-4 flex gap-4 z-10">
                                    <button
                                        type="button"
                                        onClick={capturePhoto}
                                        className="bg-white text-black p-3 rounded-full hover:bg-gray-200 transition-colors shadow-lg transform hover:scale-110"
                                    >
                                        <Camera size={24} />
                                    </button>
                                    <button
                                        type="button"
                                        onClick={() => setShowCamera(false)}
                                        className="bg-red-500 text-white p-3 rounded-full hover:bg-red-600 transition-colors shadow-lg transform hover:scale-110"
                                    >
                                        <X size={24} />
                                    </button>
                                </div>
                            </div>
                        ) : (
                            <div className="border-2 border-dashed border-gray-700 bg-gray-800/30 rounded-xl p-8 text-center hover:border-primary-500 hover:bg-gray-800/50 transition-all relative group cursor-pointer h-64 flex flex-col items-center justify-center">
                                {!preview && (
                                    <>
                                        <input
                                            type="file"
                                            onChange={handleFileChange}
                                            accept="image/*"
                                            className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
                                        />
                                        <div className="flex flex-col items-center text-gray-400 group-hover:text-primary-400 transition-colors">
                                            <div className="w-16 h-16 rounded-full bg-gray-800 flex items-center justify-center mb-4 group-hover:scale-110 transition-transform duration-300">
                                                <ImageIcon size={32} />
                                            </div>
                                            <p className="font-medium text-lg">Click or drag image to upload</p>
                                            <p className="text-sm mt-1 mb-6 opacity-70">Supports JPG, PNG</p>

                                            <div className="relative z-20">
                                                <span className="text-gray-500 text-sm mb-3 block">- OR -</span>
                                                <button
                                                    type="button"
                                                    onClick={() => setShowCamera(true)}
                                                    className="bg-gray-700 hover:bg-gray-600 text-white px-5 py-2.5 rounded-lg text-sm flex items-center gap-2 transition-all hover:shadow-lg"
                                                >
                                                    <Camera size={18} />
                                                    Take Photo
                                                </button>
                                            </div>
                                        </div>
                                    </>
                                )}

                                {preview && (
                                    <div className="relative w-full h-full flex justify-center items-center group/preview">
                                        <img src={preview} alt="Preview" className="max-h-full max-w-full object-contain rounded-lg shadow-xl" />
                                        <button
                                            type="button"
                                            onClick={(e) => {
                                                e.stopPropagation(); // Prevent file dialog
                                                setPreview(null);
                                                setFile(null);
                                            }}
                                            className="absolute top-2 right-2 bg-red-500 text-white p-2 rounded-full shadow-lg transform scale-0 group-hover/preview:scale-100 transition-all duration-200 hover:bg-red-600"
                                        >
                                            <X size={16} />
                                        </button>
                                    </div>
                                )}
                            </div>
                        )}
                    </div>

                    {status === 'success' && (
                        <div className="p-4 bg-green-500/10 border border-green-500/20 text-green-400 rounded-xl flex items-center gap-2">
                            <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                            Item registered successfully!
                        </div>
                    )}

                    {status?.type === 'error' && (
                        <div className="p-4 bg-red-500/10 border border-red-500/20 text-red-400 rounded-xl flex items-center gap-2">
                            <div className="w-2 h-2 bg-red-500 rounded-full"></div>
                            {status.message || 'Failed to register item. Please try again.'}
                        </div>
                    )}

                    <button
                        type="submit"
                        disabled={isSubmitting}
                        className="w-full bg-gradient-to-r from-primary-600 to-primary-500 hover:from-primary-500 hover:to-primary-400 text-white py-3.5 rounded-xl font-bold tracking-wide shadow-lg shadow-primary-500/20 transition-all transform hover:scale-[1.02] active:scale-[0.98] disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                    >
                        {isSubmitting ? (
                            <>
                                <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                                Uploading...
                            </>
                        ) : (
                            <>
                                <Upload size={20} />
                                Register Item
                            </>
                        )}
                    </button>
                </form>

                {/* Registered Items List */}
                <div className="flex flex-col h-full min-h-0">
                    <h3 className="text-xl font-bold mb-4 text-gray-300 flex items-center gap-2">
                        Registered Items
                        <span className="text-xs font-normal text-gray-500 bg-gray-800 px-2 py-1 rounded-full">{items.length}</span>
                    </h3>
                    <div className="grid grid-cols-2 gap-4 overflow-y-auto pr-2 custom-scrollbar content-start">
                        {items.map((item) => (
                            <div key={item.id} className="group relative bg-gray-800 rounded-xl overflow-hidden border border-gray-700 shadow-lg hover:border-primary-500 transition-all duration-300">
                                <div className="aspect-[4/3] bg-gray-900 overflow-hidden relative">
                                    <img
                                        src={fullUrl(item.reference_image)}
                                        alt={item.name}
                                        className="w-full h-full object-cover transform group-hover:scale-110 transition-transform duration-500"
                                    />
                                    <div className="absolute inset-0 bg-gradient-to-t from-gray-900/90 via-gray-900/20 to-transparent opacity-80 group-hover:opacity-100 transition-opacity"></div>
                                    <div className="absolute bottom-0 left-0 right-0 p-3 translate-y-2 group-hover:translate-y-0 transition-transform duration-300">
                                        <div className="flex justify-between items-end">
                                            <div>
                                                <p className="text-lg font-bold text-white truncate drop-shadow-md">{item.name}</p>
                                                <div className="flex items-center gap-2 mt-1 opacity-0 group-hover:opacity-100 transition-opacity duration-300 delay-75">
                                                    <span className="text-[10px] uppercase tracking-wider font-bold text-primary-400 bg-primary-500/10 px-2 py-0.5 rounded border border-primary-500/20">
                                                        ID: {item.id}
                                                    </span>
                                                </div>
                                            </div>
                                            <button
                                                onClick={(e) => handleDelete(item.id, e)}
                                                className="bg-red-500/80 hover:bg-red-600 text-white p-2 rounded-lg backdrop-blur-sm transition-all transform hover:scale-110 shadow-lg opacity-0 group-hover:opacity-100 translate-y-4 group-hover:translate-y-0"
                                                title="Delete Item"
                                            >
                                                <Trash2 size={18} />
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        ))}
                        {items.length === 0 && (
                            <div className="col-span-2 flex flex-col items-center justify-center p-8 text-gray-500 border-2 border-dashed border-gray-800 rounded-xl h-64">
                                <p>No items registered yet.</p>
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </div>
    );
};

export default RegisterItem;
