'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import axios from 'axios';
import { useAuthStore } from '../store/authStore';
import apiClient from '../services/apiClient';
import Chatbot from '../components/Chatbot';

// --- Interfaces for State Management ---
interface PlatformInfo {
  windows: boolean;
  mac: boolean;
  linux: boolean;
  ps4: boolean;
  ps5: boolean;
  xbox: boolean;
}

interface SearchResult {
  appid: number;
  name: string;
  year: string;
  publisher: string;
}

interface Game {
  appid: number;
  name: string;
  year: string;
  rating: number;
  platforms?: PlatformInfo; 
}

interface RecommendedGame {
  appid: number;
  name: string;
  platforms: PlatformInfo;
}

interface ChatMessage {
  sender: 'user' | 'bot';
  text: string;
}

export default function Home() {
  // --- Authentication and Protection ---
  const token = useAuthStore((state) => state.token);
  const logout = useAuthStore((state) => state.logout);
  const router = useRouter();

  useEffect(() => {
    // On a reload, the first render runs before the saved token is available,
    // so check the store itself instead of `token`.
    if (useAuthStore.getState().token === null) {
      router.push('/login');
    }
  }, [token, router]);

  // --- State ---
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [selectedGames, setSelectedGames] = useState<Game[]>([]);
  const [recommendations, setRecommendations] = useState<RecommendedGame[]>([]);
  const [likedGames, setLikedGames] = useState<RecommendedGame[]>([]);
  const [recommendError, setRecommendError] = useState('');
  const [feedback, setFeedback] = useState<{ [appid: number]: 'like' | 'dislike' | null }>({});

  // --- API: Search Games ---
  useEffect(() => {
    if (searchQuery.length < 3 || !token) {
      setSearchResults([]);
      return;
    }
    const fetchGames = async () => {
      try {
        const response = await apiClient.get('/search', { params: { q: searchQuery } });
        setSearchResults(response.data.results);
      } catch (error) {
        console.error("Error fetching search results:", error);
      }
    };
    const timeoutId = setTimeout(fetchGames, 300);
    return () => clearTimeout(timeoutId);
  }, [searchQuery, token]);

  // --- Select Game ---
  const handleSelectGame = async ({ appid, name, year }: SearchResult) => {
    if (selectedGames.length < 10 && !selectedGames.find(g => g.appid === appid)) {
      const newGame: Game = { appid, name, year, rating: 7 };
      setSelectedGames(prev => [...prev, newGame]);
      try {
        const response = await apiClient.get(`/game-details/${appid}`);
        const platforms = response.data.platforms;
        setSelectedGames(prev => prev.map(g => 
          g.appid === appid ? { ...g, platforms } : g
        ));
      } catch (error) {
        console.error("Error fetching game details:", error);
      }
    }
    setSearchQuery('');
    setSearchResults([]);
  };

  // --- Remove Game ---
  const handleRemoveGame = (appid: number) => {
    setSelectedGames(selectedGames.filter(game => game.appid !== appid));
  };

  // --- Change Rating ---
  const handleRatingChange = (appid: number, newRating: number) => {
    setSelectedGames(
      selectedGames.map(game => 
        game.appid === appid ? { ...game, rating: newRating } : game
      )
    );
  };

  // --- Get Recommendations ---
  const handleGetRecommendations = async () => {
    if (selectedGames.length === 0) return;
    try {
      const payload = {
        app_ids: selectedGames.map(g => g.appid),
        ratings: selectedGames.map(g => g.rating)
      };
      const response = await apiClient.post('/recommend', payload);
      setRecommendations(response.data.recommendations);
      // The backend starts a fresh profile here, so earlier likes no longer count
      setFeedback({});
      setLikedGames([]);
      setRecommendError('');
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 400) {
        setRecommendError(error.response.data.detail);
        return;
      }
      console.error("Error fetching recommendations:", error);
    }
  };

  // --- Like/Dislike Feedback ---
  const handleFeedback = async (game: RecommendedGame, userFeedback: 'like' | 'dislike') => {
    const { appid } = game;
    // Clicking the active button again removes the feedback
    const newFeedback = feedback[appid] === userFeedback ? null : userFeedback;
    setFeedback(prev => ({ ...prev, [appid]: newFeedback }));
    setLikedGames(prev => {
      const others = prev.filter(g => g.appid !== appid);
      return newFeedback === 'like' ? [...others, game] : others;
    });

    try {
      await apiClient.post('/feedback', {
        app_id: appid,
        action: newFeedback ?? 'clear',
      });
    } catch (error) {
      console.error("Error sending feedback:", error);
    }
  };

  // --- Re-recommend using profile ---
  const handleReRecommend = async () => {
    try {
      // No need to send app_ids/ratings if profile exists in backend
      const response = await apiClient.post('/recommend', {
        app_ids: [],
        ratings: []
      });
      setRecommendations(response.data.recommendations);
      setRecommendError('');
    } catch (error) {
      console.error("Error fetching re-recommendations:", error);
    }
  };

  // --- Chatbot ---
  const [isChatOpen, setIsChatOpen] = useState(false);
  const [chatQuery, setChatQuery] = useState('');
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const handleChatSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatQuery) return;
    const userMessage: ChatMessage = { sender: 'user', text: chatQuery };
    const newChatHistory = [...chatHistory, userMessage];
    setChatHistory(newChatHistory);
    try {
      const response = await apiClient.post('/chat', { query: chatQuery });
      const botMessage: ChatMessage = { sender: 'bot', text: response.data.answer };
      setChatHistory([...newChatHistory, botMessage]);
    } catch (error) {
      console.error("Error fetching chat response:", error);
    }
    setChatQuery('');
  };

  if (token === null) {
    return <div>Loading...</div>;
  }

  // --- UI ---
  return (
    <main className="flex min-h-screen flex-col items-center p-8 sm:p-24 bg-[#0d1117] text-gray-200">
      <div className="z-10 w-full max-w-2xl font-mono text-sm">
        
        <div className="flex justify-between items-center w-full mb-12">
          <h1 className="text-4xl font-bold text-white">My Game Recommendation Engine</h1>
          <button
            onClick={logout}
            className="bg-red-600 hover:bg-red-700 text-white font-bold py-2 px-4 rounded-md"
          >
            Logout
          </button>
        </div>

        {/* --- Search for Games --- */}
        <div className="relative mb-8">
          <h2 className="text-2xl mb-3 font-semibold text-gray-100">Search for Games You've Played</h2>
          <input
            type="text"
            placeholder="Type a game name..."
            className="bg-gray-200 text-black p-3 rounded-md w-full focus:outline-none focus:ring-2 focus:ring-blue-500"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          {searchResults.length > 0 && (
            <ul className="absolute z-10 bg-white text-black mt-1 rounded-md w-full shadow-lg">
              {searchResults.map((game) => (
                <li 
                  key={game.appid} 
                  className="p-2 hover:bg-gray-200 cursor-pointer"
                  onClick={() => handleSelectGame(game)}
                >
                  {game.name}
                  <span className="ml-2 text-xs text-gray-500">
                    {[game.year, game.publisher].filter(Boolean).join(' · ')}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* --- Selected Games --- */}
        <div className="mb-8">
          <h3 className="text-xl font-semibold mb-3 text-gray-100">Your Selected Games:</h3>
          {selectedGames.length > 0 ? (
            <ul className="space-y-3">
              {selectedGames.map((game) => (
                <li key={game.appid} className="bg-slate-800 text-white p-4 rounded-md">
                  <div className="flex justify-between items-center">
                    <span className="font-medium text-lg">
                      {game.name} <span className="text-sm text-gray-400">{game.year}</span>
                    </span>
                    <button 
                      onClick={() => handleRemoveGame(game.appid)}
                      className="bg-red-500 hover:bg-red-700 text-white font-bold w-8 h-8 rounded-full flex items-center justify-center"
                    >
                      &times;
                    </button>
                  </div>
                  <div className="flex items-center space-x-4 mt-3">
                    <input 
                      type="range" 
                      min="1" 
                      max="10" 
                      value={game.rating}
                      onChange={(e) => handleRatingChange(game.appid, parseInt(e.target.value))}
                      className="cursor-pointer w-full"
                    />
                    <span className="font-bold w-4 text-center">{game.rating}</span>
                  </div>
                  <div className="flex items-center space-x-2 mt-3 flex-wrap">
                    {game.platforms?.windows && <span className="bg-blue-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">Windows</span>}
                    {game.platforms?.mac && <span className="bg-gray-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">Mac</span>}
                    {game.platforms?.linux && <span className="bg-yellow-500 text-black text-xs font-semibold mt-1 px-2 py-1 rounded-full">Linux</span>}
                    {game.platforms?.ps5 && <span className="bg-indigo-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">PS5</span>}
                    {game.platforms?.ps4 && <span className="bg-indigo-400 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">PS4</span>}
                    {game.platforms?.xbox && <span className="bg-green-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">Xbox</span>}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-gray-400">No games selected yet.</p>
          )}
        </div>

        {/* --- Get & Re-recommend --- */}
        <div className="mb-8 space-x-4">
          <button
            onClick={handleGetRecommendations}
            className="bg-blue-600 hover:bg-blue-700 text-white font-bold py-3 px-6 rounded-md disabled:bg-gray-500 disabled:cursor-not-allowed"
            disabled={selectedGames.length === 0}
          >
            Get Recommendations
          </button>
          <button
            onClick={handleReRecommend}
            className="bg-green-600 hover:bg-green-700 text-white font-bold py-3 px-6 rounded-md"
          >
            Re-recommend
          </button>
          {recommendError && <p role="alert" className="mt-3 text-red-400">{recommendError}</p>}
        </div>

        {/* --- Recommendations --- */}
        <div className="w-full">
          <h2 className="text-2xl mb-3 font-semibold text-gray-100">Your Recommendations:</h2>
          {recommendations.length > 0 ? (
            <ul className="space-y-3">
              {recommendations.map((game) => (
                <li key={game.appid} className="bg-slate-800 text-white p-4 rounded-md">
                  <div className="flex justify-between items-center">
                    <span className="font-medium text-lg">{game.name}</span>
                    <div className="flex items-center space-x-2">
                      <button 
                        onClick={() => handleFeedback(game, 'like')}
                        className={`font-bold w-10 h-10 rounded-full flex items-center justify-center transition-colors ${feedback[game.appid] === 'like' ? 'bg-green-500' : 'bg-slate-700 hover:bg-slate-600'}`}
                      >
                        👍
                      </button>
                      <button 
                        onClick={() => handleFeedback(game, 'dislike')}
                        className={`font-bold w-10 h-10 rounded-full flex items-center justify-center transition-colors ${feedback[game.appid] === 'dislike' ? 'bg-red-500' : 'bg-slate-700 hover:bg-slate-600'}`}
                      >
                        👎
                      </button>
                    </div>
                  </div>
                  <div className="flex items-center space-x-2 mt-3 flex-wrap">
                    {game.platforms?.windows && <span className="bg-blue-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">Windows</span>}
                    {game.platforms?.mac && <span className="bg-gray-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">Mac</span>}
                    {game.platforms?.linux && <span className="bg-yellow-500 text-black text-xs font-semibold mt-1 px-2 py-1 rounded-full">Linux</span>}
                    {game.platforms?.ps5 && <span className="bg-indigo-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">PS5</span>}
                    {game.platforms?.ps4 && <span className="bg-indigo-400 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">PS4</span>}
                    {game.platforms?.xbox && <span className="bg-green-500 text-white text-xs font-semibold mt-1 px-2 py-1 rounded-full">Xbox</span>}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-gray-400">Select games and click the button to get recommendations.</p>
          )}
        </div>

        {/* --- Liked Games --- */}
        {likedGames.length > 0 && (
          <div className="w-full mt-8">
            <h2 className="text-2xl mb-3 font-semibold text-gray-100">Games You Liked:</h2>
            <ul className="space-y-2">
              {likedGames.map((game) => (
                <li key={game.appid} className="bg-slate-800 text-white px-4 py-3 rounded-md flex justify-between items-center">
                  <span>{game.name}</span>
                  <button
                    onClick={() => handleFeedback(game, 'like')}
                    aria-label={`Remove ${game.name} from liked games`}
                    className="bg-slate-700 hover:bg-slate-600 text-white font-bold w-8 h-8 rounded-full flex items-center justify-center"
                  >
                    &times;
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      
      <Chatbot />
    </main>
  );
}
