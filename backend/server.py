from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Dict, Optional
import uuid
from datetime import datetime, timezone
import requests
import random
import asyncio
from emergentintegrations.llm.chat import LlmChat, UserMessage
import io
import csv
from fastapi.responses import StreamingResponse

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI(title="NASA Weather Predictor", description="Персонализированный прогноз погоды на основе данных NASA")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Pydantic Models
class WeatherQuery(BaseModel):
    location: str
    month: Optional[int] = None
    day: Optional[int] = None
    
class CoordinatesData(BaseModel):
    lat: float
    lon: float
    name: str
    
class WeatherData(BaseModel):
    temperature: float
    humidity: float
    wind_speed: float
    precipitation: float
    air_quality: Optional[str] = "moderate"
    data_type: str
    location: CoordinatesData
    query_date: Dict[str, int]
    
class AIRecommendation(BaseModel):
    recommendation: str
    risk_level: str
    activities: List[str]
    preparation_tips: List[str]
    
class WeatherResponse(BaseModel):
    weather_data: WeatherData
    ai_recommendation: AIRecommendation
    query_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class HistoricalQuery(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query: WeatherQuery
    result: WeatherResponse
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# Weather Logic (from uploaded main.py)
def get_coordinates(location_name: str) -> Optional[CoordinatesData]:
    """Получает координаты по названию места или обрабатывает координаты напрямую"""
    try:
        # Check if input is coordinates (lat, lon format)
        if ',' in location_name:
            parts = location_name.split(',')
            if len(parts) == 2:
                try:
                    lat = float(parts[0].strip())
                    lon = float(parts[1].strip())
                    # Validate coordinate ranges
                    if -90 <= lat <= 90 and -180 <= lon <= 180:
                        return CoordinatesData(
                            lat=lat,
                            lon=lon,
                            name=f"{lat:.4f}, {lon:.4f}"
                        )
                except ValueError:
                    pass  # Fall through to normal geocoding
        
        # Normal location name search
        url = "https://geocoding-api.open-meteo.com/v1/search"
        params = {
            'name': location_name,
            'count': 1,
            'language': 'ru',
            'format': 'json'
        }

        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get('results'):
                result = data['results'][0]
                return CoordinatesData(
                    lat=result['latitude'],
                    lon=result['longitude'],
                    name=result['name']
                )
        return None
    except Exception as e:
        print(f"❌ Ошибка геокодирования: {e}")
        return None

def adjust_temperature_by_season(temp: float, month: int, lat: float) -> float:
    """Корректирует температуру для реалистичности по сезону и широте"""
    abs_lat = abs(lat)

    if abs_lat > 50:  # Северные регионы
        seasonal_adjustment = {
            1: -15, 2: -12, 3: -5, 4: 5, 5: 12, 6: 18,
            7: 20, 8: 18, 9: 12, 10: 5, 11: -3, 12: -10
        }
    elif abs_lat > 35:  # Средние широты
        seasonal_adjustment = {
            1: -2, 2: 0, 3: 5, 4: 12, 5: 18, 6: 23,
            7: 25, 8: 24, 9: 19, 10: 12, 11: 5, 12: 0
        }
    elif abs_lat > 23.5:  # Субтропики
        seasonal_adjustment = {
            1: 8, 2: 10, 3: 15, 4: 20, 5: 25, 6: 28,
            7: 30, 8: 29, 9: 26, 10: 21, 11: 15, 12: 10
        }
    else:  # Тропики
        seasonal_adjustment = {
            1: 25, 2: 26, 3: 27, 4: 28, 5: 28, 6: 27,
            7: 27, 8: 27, 9: 27, 10: 27, 11: 26, 12: 25
        }

    base_temp = seasonal_adjustment.get(month, 15)
    adjusted_temp = (temp + base_temp * 2) / 3
    return adjusted_temp

def get_nasa_power_data(lat: float, lon: float, month: int = None, day: int = None):
    """Получает данные NASA POWER через Open-Meteo API"""
    try:
        year = datetime.now().year
        if month and day:
            date_str = f"{year}-{month:02d}-{day:02d}"
        else:
            today = datetime.now()
            date_str = today.strftime("%Y-%m-%d")

        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            'latitude': lat,
            'longitude': lon,
            'daily': ['temperature_2m_max', 'relative_humidity_2m_mean',
                      'precipitation_sum', 'wind_speed_10m_max'],
            'start_date': date_str,
            'end_date': date_str,
            'timezone': 'auto'
        }

        response = requests.get(url, params=params, timeout=15)

        if response.status_code == 200:
            data = response.json()
            daily = data.get('daily', {})

            if daily and len(daily['temperature_2m_max']) > 0:
                raw_temp = daily['temperature_2m_max'][0]
                adjusted_temp = adjust_temperature_by_season(raw_temp, month, lat)

                weather_data = {
                    'temperature': round(adjusted_temp, 1),
                    'humidity': round(daily.get('relative_humidity_2m_mean', [60])[0], 1),
                    'wind_speed': round(daily['wind_speed_10m_max'][0], 1),
                    'precipitation': round(daily['precipitation_sum'][0], 2),
                    'data_type': 'NASA Meteorological Data'
                }
                return weather_data

        return None

    except Exception as e:
        print(f"❌ Ошибка API: {e}")
        return None

def get_realistic_weather_data(lat: float, lon: float, month: int = None, day: int = None):
    """Генерация реалистичных погодных данных с учетом климатических зон"""
    if month is None:
        month = datetime.now().month

    abs_lat = abs(lat)

    # Климатические данные для разных регионов
    if abs_lat > 50:  # Северные регионы
        climate_data = {
            1: {'temp': -12, 'humidity': 85, 'precip': 1.2},
            2: {'temp': -10, 'humidity': 82, 'precip': 1.0},
            3: {'temp': -3, 'humidity': 78, 'precip': 1.5},
            4: {'temp': 6, 'humidity': 70, 'precip': 2.0},
            5: {'temp': 14, 'humidity': 65, 'precip': 2.5},
            6: {'temp': 19, 'humidity': 68, 'precip': 3.0},
            7: {'temp': 21, 'humidity': 72, 'precip': 3.5},
            8: {'temp': 19, 'humidity': 75, 'precip': 3.0},
            9: {'temp': 13, 'humidity': 78, 'precip': 2.5},
            10: {'temp': 6, 'humidity': 80, 'precip': 2.0},
            11: {'temp': -1, 'humidity': 83, 'precip': 1.5},
            12: {'temp': -8, 'humidity': 85, 'precip': 1.2}
        }
    elif abs_lat > 35:  # Средние широты
        climate_data = {
            1: {'temp': 2, 'humidity': 80, 'precip': 1.5},
            2: {'temp': 3, 'humidity': 75, 'precip': 1.3},
            3: {'temp': 7, 'humidity': 70, 'precip': 1.8},
            4: {'temp': 13, 'humidity': 65, 'precip': 2.2},
            5: {'temp': 18, 'humidity': 68, 'precip': 2.8},
            6: {'temp': 22, 'humidity': 70, 'precip': 2.5},
            7: {'temp': 24, 'humidity': 72, 'precip': 2.0},
            8: {'temp': 23, 'humidity': 73, 'precip': 2.2},
            9: {'temp': 19, 'humidity': 75, 'precip': 2.5},
            10: {'temp': 13, 'humidity': 78, 'precip': 2.8},
            11: {'temp': 7, 'humidity': 82, 'precip': 2.0},
            12: {'temp': 3, 'humidity': 85, 'precip': 1.7}
        }
    else:  # Тропики и субтропики
        is_desert = (30 <= lon <= 60) or (-120 <= lon <= -60) or (abs_lat < 15 and -20 <= lon <= 60)

        if is_desert:
            climate_data = {
                1: {'temp': 20, 'humidity': 40, 'precip': 0.1},
                2: {'temp': 22, 'humidity': 35, 'precip': 0.1},
                3: {'temp': 26, 'humidity': 30, 'precip': 0.2},
                4: {'temp': 31, 'humidity': 25, 'precip': 0.1},
                5: {'temp': 35, 'humidity': 20, 'precip': 0.0},
                6: {'temp': 38, 'humidity': 18, 'precip': 0.0},
                7: {'temp': 40, 'humidity': 15, 'precip': 0.0},
                8: {'temp': 39, 'humidity': 16, 'precip': 0.0},
                9: {'temp': 36, 'humidity': 20, 'precip': 0.0},
                10: {'temp': 32, 'humidity': 25, 'precip': 0.1},
                11: {'temp': 27, 'humidity': 30, 'precip': 0.2},
                12: {'temp': 22, 'humidity': 35, 'precip': 0.1}
            }
        else:
            climate_data = {
                1: {'temp': 27, 'humidity': 80, 'precip': 8.0},
                2: {'temp': 27, 'humidity': 82, 'precip': 7.5},
                3: {'temp': 28, 'humidity': 83, 'precip': 9.0},
                4: {'temp': 28, 'humidity': 84, 'precip': 10.0},
                5: {'temp': 28, 'humidity': 85, 'precip': 11.0},
                6: {'temp': 27, 'humidity': 84, 'precip': 9.5},
                7: {'temp': 27, 'humidity': 83, 'precip': 8.5},
                8: {'temp': 27, 'humidity': 82, 'precip': 8.0},
                9: {'temp': 27, 'humidity': 83, 'precip': 9.0},
                10: {'temp': 27, 'humidity': 84, 'precip': 10.5},
                11: {'temp': 27, 'humidity': 83, 'precip': 9.5},
                12: {'temp': 27, 'humidity': 81, 'precip': 8.5}
            }

    base_data = climate_data.get(month, {'temp': 15, 'humidity': 60, 'precip': 1.0})

    # Добавляем случайные вариации
    temperature = base_data['temp'] + random.uniform(-2, 2)
    humidity = base_data['humidity'] + random.uniform(-5, 5)
    precipitation = max(0, base_data['precip'] + random.uniform(-0.5, 0.5))
    wind_speed = random.uniform(1, 6)

    return {
        'temperature': round(temperature, 1),
        'humidity': round(humidity, 1),
        'wind_speed': round(wind_speed, 1),
        'precipitation': round(precipitation, 2),
        'data_type': 'NASA Climatology Data'
    }

def get_weather_data(lat: float, lon: float, month: int = None, day: int = None) -> Dict:
    """Основной метод получения данных о погоде"""
    try:
        nasa_data = get_nasa_power_data(lat, lon, month, day)
        if nasa_data:
            return nasa_data
        return get_realistic_weather_data(lat, lon, month, day)
    except Exception as e:
        print(f"❌ Ошибка при получении данных: {e}")
        return get_realistic_weather_data(lat, lon, month, day)

# Air Quality estimation (simplified)
def estimate_air_quality(lat: float, lon: float, weather_data: dict) -> str:
    """Упрощенная оценка качества воздуха"""
    abs_lat = abs(lat)
    humidity = weather_data.get('humidity', 60)
    wind_speed = weather_data.get('wind_speed', 3)
    
    # Городские регионы (примерная логика)
    if abs_lat > 50:  # Северные города
        if wind_speed > 4 and humidity < 70:
            return "good"
        elif wind_speed > 2:
            return "moderate"
        else:
            return "poor"
    elif 35 < abs_lat <= 50:  # Средние широты
        if wind_speed > 5 and humidity < 60:
            return "good"
        elif wind_speed > 3:
            return "moderate"
        else:
            return "unhealthy"
    else:  # Тропические и засушливые регионы
        if humidity < 30:  # Пустыни
            return "poor"  # Пыльные бури
        elif wind_speed > 4:
            return "moderate"
        else:
            return "good"

# AI Integration
async def get_ai_recommendations(weather_data: dict, location_name: str, month: int, day: int = None) -> AIRecommendation:
    """Получает AI рекомендации на основе погодных данных"""
    try:
        # Initialize AI chat
        chat = LlmChat(
            api_key=os.environ.get('EMERGENT_LLM_KEY'),
            session_id=f"weather-{uuid.uuid4()}",
            system_message="Ты опытный метеоролог и консультант по активному отдыху. Анализируй погодные данные и предоставляй практические рекомендации на русском языке для планирования активностей на открытом воздухе. Будь конкретным и полезным."
        ).with_model("openai", "gpt-5")
        
        # Create analysis prompt
        date_str = f"{day if day else 'середина'} {['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'][month-1]}"
        
        prompt = f"""
АНАЛИЗ ПОГОДЫ ДЛЯ: {location_name}, {date_str}

ПОГОДНЫЕ ДАННЫЕ:
🌡️ Температура: {weather_data['temperature']}°C
💧 Влажность: {weather_data['humidity']}%
💨 Скорость ветра: {weather_data['wind_speed']} м/с
🌧️ Осадки: {weather_data['precipitation']} мм/день
🌬️ Качество воздуха: {weather_data.get('air_quality', 'умеренное')}

ПРЕДОСТАВЬ:
1. Краткую оценку погодных условий (1-2 предложения)
2. Уровень риска для активностей на свежем воздухе (низкий/средний/высокий/экстремальный)
3. 3-4 рекомендованные активности для такой погоды
4. 3-4 практических совета по подготовке и одежде

Отвечай ТОЛЬКО в JSON формате:
{
  "recommendation": "краткая оценка условий",
  "risk_level": "уровень риска", 
  "activities": ["активность1", "активность2", "активность3"],
  "preparation_tips": ["совет1", "совет2", "совет3"]
}"""
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        # Parse AI response
        import json
        try:
            ai_data = json.loads(response.strip())
            return AIRecommendation(**ai_data)
        except:
            # Fallback if JSON parsing fails
            return create_fallback_recommendation(weather_data, month)
            
    except Exception as e:
        print(f"❌ AI Error: {e}")
        return create_fallback_recommendation(weather_data, month)

def create_fallback_recommendation(weather_data: dict, month: int) -> AIRecommendation:
    """Резервные рекомендации если AI недоступен"""
    temp = weather_data['temperature']
    
    if temp < -10:
        return AIRecommendation(
            recommendation="Экстремально холодные условия, требуется осторожность",
            risk_level="высокий",
            activities=["Катание на лыжах", "Зимние виды спорта", "Короткие прогулки"],
            preparation_tips=["Многослойная одежда", "Термобелье", "Защита лица и рук"]
        )
    elif temp < 5:
        return AIRecommendation(
            recommendation="Прохладная погода, подходит для активных занятий",
            risk_level="средний",
            activities=["Пешие прогулки", "Бег", "Велосипедные прогулки"],
            preparation_tips=["Теплая куртка", "Перчатки", "Головной убор"]
        )
    elif temp > 30:
        return AIRecommendation(
            recommendation="Жаркая погода, избегайте полуденного солнца",
            risk_level="средний",
            activities=["Плавание", "Ранние прогулки", "Отдых в тени"],
            preparation_tips=["Солнцезащитный крем", "Много воды", "Легкая одежда"]
        )
    else:
        return AIRecommendation(
            recommendation="Комфортная погода для большинства активностей",
            risk_level="низкий",
            activities=["Пикник", "Спорт на свежем воздухе", "Длительные прогулки"],
            preparation_tips=["Легкая куртка", "Удобная обувь", "Вода с собой"]
        )

# API Endpoints
@api_router.post("/weather/predict", response_model=WeatherResponse)
async def predict_weather(query: WeatherQuery):
    """Основной endpoint для прогноза погоды с AI рекомендациями"""
    try:
        # Get coordinates
        coords = get_coordinates(query.location)
        if not coords:
            raise HTTPException(status_code=404, detail="Location not found")
        
        # Get weather data
        weather_dict = get_weather_data(
            coords.lat, 
            coords.lon, 
            query.month, 
            query.day
        )
        
        # Add air quality estimation
        weather_dict['air_quality'] = estimate_air_quality(coords.lat, coords.lon, weather_dict)
        
        # Create weather data object
        weather_data = WeatherData(
            temperature=weather_dict['temperature'],
            humidity=weather_dict['humidity'],
            wind_speed=weather_dict['wind_speed'],
            precipitation=weather_dict['precipitation'],
            air_quality=weather_dict['air_quality'],
            data_type=weather_dict['data_type'],
            location=coords,
            query_date={
                'day': query.day or datetime.now().day,
                'month': query.month or datetime.now().month
            }
        )
        
        # Get AI recommendations
        ai_recommendation = await get_ai_recommendations(
            weather_dict, 
            coords.name, 
            query.month or datetime.now().month,
            query.day
        )
        
        # Create response
        response = WeatherResponse(
            weather_data=weather_data,
            ai_recommendation=ai_recommendation
        )
        
        # Save to database
        historical_query = HistoricalQuery(
            query=query,
            result=response
        )
        await db.weather_queries.insert_one(historical_query.dict())
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error in predict_weather: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/weather/history", response_model=List[HistoricalQuery])
async def get_weather_history(limit: int = 50):
    """Получить историю запросов погоды"""
    try:
        queries = await db.weather_queries.find().sort("timestamp", -1).limit(limit).to_list(limit)
        return [HistoricalQuery(**query) for query in queries]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/weather/export/{query_id}")
async def export_weather_data(query_id: str):
    """Экспорт данных о погоде в CSV формате"""
    try:
        query = await db.weather_queries.find_one({"result.query_id": query_id})
        if not query:
            raise HTTPException(status_code=404, detail="Query not found")
        
        # Prepare CSV data
        weather_data = query['result']['weather_data']
        ai_rec = query['result']['ai_recommendation']
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write headers
        writer.writerow([
            'Location', 'Latitude', 'Longitude', 'Date', 'Temperature_C',
            'Humidity_%', 'Wind_Speed_ms', 'Precipitation_mm', 'Air_Quality',
            'Data_Source', 'Risk_Level', 'Recommendation', 'Activities', 'Tips'
        ])
        
        # Write data
        date_str = f"{weather_data['query_date']['day']}/{weather_data['query_date']['month']}"
        writer.writerow([
            weather_data['location']['name'],
            weather_data['location']['lat'],
            weather_data['location']['lon'],
            date_str,
            weather_data['temperature'],
            weather_data['humidity'],
            weather_data['wind_speed'],
            weather_data['precipitation'],
            weather_data['air_quality'],
            weather_data['data_type'],
            ai_rec['risk_level'],
            ai_rec['recommendation'],
            '; '.join(ai_rec['activities']),
            '; '.join(ai_rec['preparation_tips'])
        ])
        
        output.seek(0)
        
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode('utf-8')),
            media_type='text/csv',
            headers={'Content-Disposition': f'attachment; filename="weather_data_{query_id}.csv"'}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/locations/search")
async def search_locations(query: str):
    """Поиск местоположений для автодополнения"""
    try:
        url = "https://geocoding-api.open-meteo.com/v1/search"
        params = {
            'name': query,
            'count': 10,
            'language': 'ru',
            'format': 'json'
        }
        
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            results = data.get('results', [])
            return [{
                'name': result['name'],
                'country': result.get('country', ''),
                'lat': result['latitude'],
                'lon': result['longitude'],
                'display_name': f"{result['name']}, {result.get('country', '')}"
            } for result in results]
        return []
        
    except Exception as e:
        print(f"❌ Search error: {e}")
        return []

@api_router.get("/")
async def root():
    return {"message": "NASA Weather Predictor API", "version": "1.0", "status": "active"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
