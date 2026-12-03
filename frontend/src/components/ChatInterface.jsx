import React, { useState, useRef, useEffect } from 'react';
import { Send, Bot, User, Mic, MicOff, Volume2, VolumeX } from 'lucide-react';
import { apiFetch } from '../api';

const ChatInterface = () => {
    const [messages, setMessages] = useState([
        { role: 'bot', text: 'Hello! I am your AI Assistant. Ask me about your lost items.' }
    ]);
    const [input, setInput] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [isListening, setIsListening] = useState(false);
    const [voiceEnabled, setVoiceEnabled] = useState(true);
    const [speechSupported, setSpeechSupported] = useState(false);

    // Refs keep async callbacks (speech recognition results) in sync with state
    const recognitionRef = useRef(null);
    const sendMessageRef = useRef(null);
    const voiceEnabledRef = useRef(true);

    useEffect(() => {
        sendMessageRef.current = sendMessage;
    });

    useEffect(() => {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        setSpeechSupported(!!SpeechRecognition);

        if (!SpeechRecognition) return;

        const recognition = new SpeechRecognition();
        recognition.lang = 'en-US';
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript.trim();
            setIsListening(false);
            if (transcript) {
                sendMessageRef.current(transcript);
            }
        };
        recognition.onerror = () => setIsListening(false);
        recognition.onend = () => setIsListening(false);

        recognitionRef.current = recognition;
    }, []);

    const speak = (text) => {
        if (!voiceEnabledRef.current || !('speechSynthesis' in window)) return;
        window.speechSynthesis.cancel(); // Don't let replies overlap
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = 'en-US';
        window.speechSynthesis.speak(utterance);
    };

    const sendMessage = async (overrideText) => {
        const text = (overrideText ?? input).trim();
        if (!text) return;

        const userMsg = { role: 'user', text };
        setMessages(prev => [...prev, userMsg]);
        setInput('');
        setIsLoading(true);

        try {
            const formData = new FormData();
            formData.append('query', text);

            const response = await apiFetch('/chat/', {
                method: 'POST',
                body: formData,
            });
            const data = await response.json();

            const responseText = data.response || "I'm sorry, I didn't have a response for that.";
            setMessages(prev => [...prev, { role: 'bot', text: responseText }]);
            speak(responseText);
        } catch (error) {
            setMessages(prev => [...prev, { role: 'bot', text: "Sorry, I couldn't reach the server." }]);
        } finally {
            setIsLoading(false);
        }
    };

    const toggleListening = () => {
        const recognition = recognitionRef.current;
        if (!recognition) return;

        if (isListening) {
            recognition.stop();
            setIsListening(false);
            return;
        }

        try {
            recognition.start();
            setIsListening(true);
        } catch (error) {
            setIsListening(false);
        }
    };

    const toggleVoice = () => {
        const next = !voiceEnabledRef.current;
        voiceEnabledRef.current = next;
        setVoiceEnabled(next);
        if (!next && 'speechSynthesis' in window) {
            window.speechSynthesis.cancel();
        }
    };

    return (
        <div className="flex flex-col h-full bg-gray-900/50 backdrop-blur-sm rounded-xl border border-gray-800 overflow-hidden">
            <div className="p-4 bg-gray-800/50 border-b border-gray-700 font-bold flex items-center gap-2">
                <Bot size={20} className="text-primary-400" />
                <span className="flex-1">AI Voice Assistant</span>
                <button
                    onClick={toggleVoice}
                    title={voiceEnabled ? 'Mute voice replies' : 'Unmute voice replies'}
                    className={`p-2 rounded-lg transition-colors ${voiceEnabled
                        ? 'text-primary-400 hover:bg-gray-700'
                        : 'text-gray-500 hover:bg-gray-700'
                        }`}
                >
                    {voiceEnabled ? <Volume2 size={18} /> : <VolumeX size={18} />}
                </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-4">
                {messages.map((msg, idx) => (
                    <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                        <div className={`max-w-[80%] p-3 rounded-lg ${msg.role === 'user'
                            ? 'bg-primary-600 text-white rounded-br-none'
                            : 'bg-gray-700 text-gray-200 rounded-bl-none'
                            }`}>
                            {msg.text}
                        </div>
                    </div>
                ))}
                {isLoading && (
                    <div className="flex justify-start">
                        <div className="bg-gray-700 text-gray-200 p-3 rounded-lg rounded-bl-none animate-pulse">
                            Thinking...
                        </div>
                    </div>
                )}
                {isListening && (
                    <div className="flex justify-start">
                        <div className="bg-gray-800 text-gray-300 p-3 rounded-lg rounded-bl-none border border-primary-500/40 flex items-center gap-2">
                            <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse"></span>
                            Listening... speak now
                        </div>
                    </div>
                )}
            </div>

            <div className="p-4 bg-gray-800/50 border-t border-gray-700 flex gap-2">
                <button
                    onClick={toggleListening}
                    disabled={!speechSupported || isLoading}
                    title={speechSupported ? (isListening ? 'Stop listening' : 'Ask by voice') : 'Voice input needs Chrome or Edge'}
                    className={`p-2 rounded-lg transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${isListening
                        ? 'bg-red-500/20 text-red-400 animate-pulse'
                        : 'text-primary-400 hover:bg-gray-700'
                        }`}
                >
                    {isListening ? <MicOff size={20} /> : <Mic size={20} />}
                </button>
                <input
                    type="text"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyPress={(e) => e.key === 'Enter' && sendMessage()}
                    placeholder="Where is my wallet?"
                    className="flex-1 bg-gray-900 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-primary-500"
                />
                <button
                    onClick={() => sendMessage()}
                    disabled={isLoading}
                    className="bg-primary-600 hover:bg-primary-700 text-white p-2 rounded-lg transition-colors disabled:opacity-50"
                >
                    <Send size={20} />
                </button>
            </div>
        </div>
    );
};

export default ChatInterface;
