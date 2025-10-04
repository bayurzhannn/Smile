import React, { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import './App.css';
import { Button } from './components/ui/button';
import { Input } from './components/ui/input';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './components/ui/card';
import { Badge } from './components/ui/badge';
import { Separator } from './components/ui/separator';
import { AlertCircle, Cloud, Thermometer, Wind, Droplets, MapPin, Calendar, Download, Search, Globe } from 'lucide-react';
import { Alert, AlertDescription } from './components/ui/alert';
import { toast } from 'sonner';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || 'http://localhost:8001';

function App() {
  const [location, setLocation] = useState('');
  const [day, setDay] = useState('');
  const [month, setMonth] = useState('');
  const [weatherData, setWeatherData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [mapLoaded, setMapLoaded] = useState(false);
  const [locationSuggestions, setLocationSuggestions] = useState([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [selectedCoords, setSelectedCoords] = useState(null);
  const mapRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const markerRef = useRef(null);

  // Initialize OpenStreetMap
  useEffect(() => {
    const initMap = () => {
      if (window.L && mapRef.current && !mapInstanceRef.current) {
        mapInstanceRef.current = window.L.map(mapRef.current).setView([55.7558, 37.6176], 5);
        
        window.L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
          attribution: '© OpenStreetMap contributors'
        }).addTo(mapInstanceRef.current);

        // Add click handler for map
        mapInstanceRef.current.on('click', async (e) => {
          const { lat, lng } = e.latlng;
          setSelectedCoords({ lat: lat.toFixed(4), lon: lng.toFixed(4) });
          
          // Add/update marker
          if (markerRef.current) {
            mapInstanceRef.current.removeLayer(markerRef.current);
          }
          markerRef.current = window.L.marker([lat, lng]).addTo(mapInstanceRef.current);
          
          // Reverse geocoding to get location name
          try {
            // Use a more reliable reverse geocoding approach
            const response = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat.toFixed(6)}&lon=${lng.toFixed(6)}&addressdetails=1&accept-language=ru,en`);
            if (response.ok) {
              const data = await response.json();
              if (data && data.display_name) {
                // Extract city/town name from display name
                const addressParts = data.display_name.split(', ');
                const cityName = addressParts[0] || addressParts[1] || data.display_name;
                setLocation(cityName);
              } else {
                setLocation(`${lat.toFixed(4)}, ${lng.toFixed(4)}`);
              }
            } else {
              setLocation(`${lat.toFixed(4)}, ${lng.toFixed(4)}`);
            }
          } catch (error) {
            console.log('Reverse geocoding error:', error);
            setLocation(`${lat.toFixed(4)}, ${lng.toFixed(4)}`);
          }
        });
        
        setMapLoaded(true);
      }
    };

    // Load Leaflet CSS and JS
    if (!document.querySelector('link[href*="leaflet"]')) {
      const css = document.createElement('link');
      css.rel = 'stylesheet';
      css.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
      css.integrity = 'sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=';
      css.crossOrigin = '';
      document.head.appendChild(css);
    }

    if (!window.L) {
      const script = document.createElement('script');
      script.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
      script.integrity = 'sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=';
      script.crossOrigin = '';
      script.onload = initMap;
      document.head.appendChild(script);
    } else {
      initMap();
    }
  }, []);

  // Search for locations
  const searchLocations = async (query) => {
    if (query.length < 2) {
      setLocationSuggestions([]);
      setShowSuggestions(false);
      return;
    }

    try {
      const response = await axios.get(`${BACKEND_URL}/api/locations/search`, {
        params: { query }
      });
      setLocationSuggestions(response.data.slice(0, 5));
      setShowSuggestions(true);
    } catch (error) {
      console.error('Location search error:', error);
    }
  };

  // Select location from suggestions
  const selectLocation = (suggestion) => {
    setLocation(suggestion.display_name);
    setSelectedCoords({ lat: suggestion.lat, lon: suggestion.lon });
    setShowSuggestions(false);
    
    // Update map view
    if (mapInstanceRef.current) {
      mapInstanceRef.current.setView([suggestion.lat, suggestion.lon], 10);
      
      if (markerRef.current) {
        mapInstanceRef.current.removeLayer(markerRef.current);
      }
      markerRef.current = window.L.marker([suggestion.lat, suggestion.lon]).addTo(mapInstanceRef.current);
    }
  };

  // Predict weather
  const predictWeather = async () => {
    if (!location.trim()) {
      toast.error('Пожалуйста, выберите местоположение');
      return;
    }

    setLoading(true);
    try {
      const requestData = {
        location: location,
        month: month ? parseInt(month) : null,
        day: day ? parseInt(day) : null
      };

      const response = await axios.post(`${BACKEND_URL}/api/weather/predict`, requestData);
      setWeatherData(response.data);
      toast.success('Прогноз готов!');
    } catch (error) {
      console.error('Weather prediction error:', error);
      toast.error('Ошибка получения прогноза погоды');
    } finally {
      setLoading(false);
    }
  };

  // Export data
  const exportData = async () => {
    if (!weatherData?.query_id) {
      toast.error('Нет данных для экспорта');
      return;
    }

    try {
      const response = await axios.get(`${BACKEND_URL}/api/weather/export/${weatherData.query_id}`, {
        responseType: 'blob'
      });
      
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `weather_data_${weatherData.query_id}.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      
      toast.success('Данные экспортированы!');
    } catch (error) {
      console.error('Export error:', error);
      toast.error('Ошибка экспорта данных');
    }
  };

  // Get risk level color
  const getRiskColor = (level) => {
    switch (level?.toLowerCase()) {
      case 'низкий': return 'bg-green-100 text-green-800 border-green-200';
      case 'средний': return 'bg-yellow-100 text-yellow-800 border-yellow-200';
      case 'высокий': return 'bg-orange-100 text-orange-800 border-orange-200';
      case 'экстремальный': return 'bg-red-100 text-red-800 border-red-200';
      default: return 'bg-gray-100 text-gray-800 border-gray-200';
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-sky-50 via-blue-50 to-indigo-100">
      {/* Header */}
      <header className="bg-white/80 backdrop-blur-md border-b border-sky-200 shadow-sm sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-3">
              <div className="bg-gradient-to-br from-blue-600 to-indigo-600 p-2.5 rounded-xl shadow-lg">
                <Globe className="h-6 w-6 text-white" />
              </div>
              <div>
                <h1 className="text-2xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent">
                  NASA Weather Predictor
                </h1>
                <p className="text-sm text-slate-600">Персонализированный прогноз на основе данных NASA</p>
              </div>
            </div>
            
            {weatherData && (
              <Button 
                onClick={exportData}
                variant="outline"
                size="sm"
                className="bg-white/70 border-blue-200 hover:bg-blue-50"
                data-testid="export-csv-button"
              >
                <Download className="h-4 w-4 mr-2" />
                Экспорт CSV
              </Button>
            )}
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          
          {/* Left Panel - Controls */}
          <div className="space-y-6">
            
            {/* Location Search */}
            <Card className="bg-white/70 backdrop-blur-sm border-0 shadow-xl" data-testid="location-search-card">
              <CardHeader className="pb-4">
                <CardTitle className="flex items-center space-x-2 text-slate-800">
                  <MapPin className="h-5 w-5 text-blue-600" />
                  <span>Выбор местоположения</span>
                </CardTitle>
                <CardDescription className="text-slate-600">
                  Введите название города или кликните на карте
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="relative">
                  <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
                  <Input
                    placeholder="Москва, Санкт-Петербург, Сочи..."
                    value={location}
                    onChange={(e) => {
                      setLocation(e.target.value);
                      searchLocations(e.target.value);
                    }}
                    onFocus={() => setShowSuggestions(locationSuggestions.length > 0)}
                    onBlur={() => setTimeout(() => setShowSuggestions(false), 200)}
                    className="pl-10 bg-white/80 border-slate-200 focus:border-blue-400 focus:ring-blue-400"
                    data-testid="location-input"
                  />
                  
                  {showSuggestions && locationSuggestions.length > 0 && (
                    <div className="absolute top-full left-0 right-0 bg-white border border-slate-200 rounded-md shadow-lg z-10 mt-1">
                      {locationSuggestions.map((suggestion, index) => (
                        <button
                          key={index}
                          onClick={() => selectLocation(suggestion)}
                          className="w-full text-left px-4 py-3 hover:bg-blue-50 border-b border-slate-100 last:border-b-0 transition-colors"
                          data-testid={`location-suggestion-${index}`}
                        >
                          <div className="font-medium text-slate-800">{suggestion.name}</div>
                          <div className="text-sm text-slate-500">{suggestion.country}</div>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                
                {selectedCoords && (
                  <div className="text-sm text-slate-600 bg-blue-50 p-3 rounded-lg">
                    <div className="flex items-center space-x-2">
                      <MapPin className="h-4 w-4" />
                      <span>Координаты: {selectedCoords.lat}°, {selectedCoords.lon}°</span>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Date Selection */}
            <Card className="bg-white/70 backdrop-blur-sm border-0 shadow-xl" data-testid="date-selection-card">
              <CardHeader className="pb-4">
                <CardTitle className="flex items-center space-x-2 text-slate-800">
                  <Calendar className="h-5 w-5 text-blue-600" />
                  <span>Выбор даты</span>
                </CardTitle>
                <CardDescription className="text-slate-600">
                  Оставьте пустым для текущей даты
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">День</label>
                    <Input
                      type="number"
                      min="1"
                      max="31"
                      placeholder="15"
                      value={day}
                      onChange={(e) => setDay(e.target.value)}
                      className="bg-white/80 border-slate-200 focus:border-blue-400 focus:ring-blue-400"
                      data-testid="day-input"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">Месяц</label>
                    <Input
                      type="number"
                      min="1"
                      max="12"
                      placeholder="7"
                      value={month}
                      onChange={(e) => setMonth(e.target.value)}
                      className="bg-white/80 border-slate-200 focus:border-blue-400 focus:ring-blue-400"
                      data-testid="month-input"
                    />
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* Predict Button */}
            <Button 
              onClick={predictWeather}
              disabled={loading || !location.trim()}
              className={`w-full py-3 text-lg font-semibold shadow-lg transition-all duration-200 transform hover:scale-[1.02] ${
                loading || !location.trim() 
                  ? 'bg-gray-400 cursor-not-allowed text-gray-300' 
                  : 'bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white'
              }`}
              data-testid="predict-weather-button"
            >
              {loading ? (
                <div className="flex items-center space-x-2">
                  <div className="animate-spin rounded-full h-5 w-5 border-2 border-white border-t-transparent" />
                  <span>Анализирую данные NASA...</span>
                </div>
              ) : (
                <div className="flex items-center space-x-2">
                  <Cloud className="h-5 w-5" />
                  <span>Получить прогноз</span>
                </div>
              )}
            </Button>
          </div>

          {/* Right Panel - Map & Results */}
          <div className="space-y-6">
            
            {/* Interactive Map */}
            <Card className="bg-white/70 backdrop-blur-sm border-0 shadow-xl" data-testid="interactive-map">
              <CardHeader className="pb-4">
                <CardTitle className="text-slate-800">Интерактивная карта</CardTitle>
                <CardDescription className="text-slate-600">
                  Кликните на карте для выбора местоположения
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div 
                  ref={mapRef} 
                  className="h-80 w-full rounded-lg border-2 border-slate-200 bg-slate-100"
                  style={{ minHeight: '320px' }}
                />
                {!mapLoaded && (
                  <div className="absolute inset-0 flex items-center justify-center bg-slate-100 rounded-lg">
                    <div className="text-slate-500">Загрузка карты...</div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Weather Results */}
            {weatherData && (
              <div className="space-y-6" data-testid="weather-results">
                
                {/* Weather Data Card */}
                <Card className="bg-white/80 backdrop-blur-sm border-0 shadow-xl">
                  <CardHeader>
                    <CardTitle className="text-slate-800">Данные о погоде</CardTitle>
                    <CardDescription className="text-slate-600">
                      {weatherData.weather_data.location.name} • {weatherData.weather_data.query_date.day}/{weatherData.weather_data.query_date.month}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="grid grid-cols-2 gap-4">
                      
                      <div className="bg-gradient-to-br from-red-50 to-orange-50 p-4 rounded-xl border border-red-100">
                        <div className="flex items-center space-x-3">
                          <Thermometer className="h-8 w-8 text-red-600" />
                          <div>
                            <div className="text-2xl font-bold text-red-700">
                              {weatherData.weather_data.temperature}°C
                            </div>
                            <div className="text-sm text-red-600">Температура</div>
                          </div>
                        </div>
                      </div>
                      
                      <div className="bg-gradient-to-br from-blue-50 to-sky-50 p-4 rounded-xl border border-blue-100">
                        <div className="flex items-center space-x-3">
                          <Wind className="h-8 w-8 text-blue-600" />
                          <div>
                            <div className="text-2xl font-bold text-blue-700">
                              {weatherData.weather_data.wind_speed} м/с
                            </div>
                            <div className="text-sm text-blue-600">Ветер</div>
                          </div>
                        </div>
                      </div>
                      
                      <div className="bg-gradient-to-br from-cyan-50 to-blue-50 p-4 rounded-xl border border-cyan-100">
                        <div className="flex items-center space-x-3">
                          <Droplets className="h-8 w-8 text-cyan-600" />
                          <div>
                            <div className="text-2xl font-bold text-cyan-700">
                              {weatherData.weather_data.humidity}%
                            </div>
                            <div className="text-sm text-cyan-600">Влажность</div>
                          </div>
                        </div>
                      </div>
                      
                      <div className="bg-gradient-to-br from-indigo-50 to-purple-50 p-4 rounded-xl border border-indigo-100">
                        <div className="flex items-center space-x-3">
                          <Cloud className="h-8 w-8 text-indigo-600" />
                          <div>
                            <div className="text-2xl font-bold text-indigo-700">
                              {weatherData.weather_data.precipitation} мм
                            </div>
                            <div className="text-sm text-indigo-600">Осадки</div>
                          </div>
                        </div>
                      </div>
                      
                    </div>
                    
                    <Separator className="my-4" />
                    
                    <div className="flex items-center justify-between">
                      <div className="text-sm text-slate-600">
                        Источник: {weatherData.weather_data.data_type}
                      </div>
                      <Badge variant="outline" className="bg-emerald-50 text-emerald-700 border-emerald-200">
                        Качество воздуха: {weatherData.weather_data.air_quality}
                      </Badge>
                    </div>
                  </CardContent>
                </Card>

                {/* AI Recommendations */}
                <Card className="bg-white/80 backdrop-blur-sm border-0 shadow-xl">
                  <CardHeader>
                    <CardTitle className="flex items-center space-x-2 text-slate-800">
                      <AlertCircle className="h-5 w-5 text-amber-600" />
                      <span>AI Рекомендации</span>
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    
                    <Alert className="bg-blue-50 border-blue-200">
                      <AlertDescription className="text-blue-800">
                        {weatherData.ai_recommendation.recommendation}
                      </AlertDescription>
                    </Alert>
                    
                    <div className="flex items-center space-x-2">
                      <span className="text-sm font-medium text-slate-700">Уровень риска:</span>
                      <Badge className={getRiskColor(weatherData.ai_recommendation.risk_level)}>
                        {weatherData.ai_recommendation.risk_level}
                      </Badge>
                    </div>
                    
                    <div>
                      <h4 className="font-semibold text-slate-800 mb-2">Рекомендуемые активности:</h4>
                      <div className="flex flex-wrap gap-2">
                        {weatherData.ai_recommendation.activities.map((activity, index) => (
                          <Badge key={index} variant="outline" className="bg-green-50 text-green-700 border-green-200">
                            {activity}
                          </Badge>
                        ))}
                      </div>
                    </div>
                    
                    <div>
                      <h4 className="font-semibold text-slate-800 mb-2">Советы по подготовке:</h4>
                      <div className="space-y-2">
                        {weatherData.ai_recommendation.preparation_tips.map((tip, index) => (
                          <div key={index} className="flex items-start space-x-2">
                            <div className="w-2 h-2 bg-blue-600 rounded-full mt-2 flex-shrink-0" />
                            <span className="text-slate-700">{tip}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;