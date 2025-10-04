import requests
import sys
import json
from datetime import datetime
import time

class NASAWeatherAPITester:
    def __init__(self, base_url="https://weatherpredict.preview.emergentagent.com"):
        self.base_url = base_url
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name, success, details=""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {details}")
        
        self.test_results.append({
            "test": name,
            "success": success,
            "details": details
        })

    def test_api_root(self):
        """Test root API endpoint"""
        try:
            response = requests.get(f"{self.base_url}/api/", timeout=10)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            if success:
                data = response.json()
                details += f", Message: {data.get('message', 'N/A')}"
            self.log_test("API Root Endpoint", success, details)
            return success
        except Exception as e:
            self.log_test("API Root Endpoint", False, str(e))
            return False

    def test_location_search(self):
        """Test location search endpoint"""
        try:
            # Test with Russian city name
            response = requests.get(f"{self.base_url}/api/locations/search", 
                                  params={"query": "Москва"}, timeout=10)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                if isinstance(data, list) and len(data) > 0:
                    details += f", Found {len(data)} locations"
                    # Check if Moscow is in results
                    moscow_found = any("Москва" in loc.get("name", "") or "Moscow" in loc.get("name", "") 
                                     for loc in data)
                    if moscow_found:
                        details += ", Moscow found in results"
                    else:
                        success = False
                        details += ", Moscow not found in results"
                else:
                    success = False
                    details += ", No locations returned"
            
            self.log_test("Location Search (Russian)", success, details)
            return success
        except Exception as e:
            self.log_test("Location Search (Russian)", False, str(e))
            return False

    def test_location_search_english(self):
        """Test location search with English city name"""
        try:
            response = requests.get(f"{self.base_url}/api/locations/search", 
                                  params={"query": "London"}, timeout=10)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                if isinstance(data, list) and len(data) > 0:
                    details += f", Found {len(data)} locations"
                else:
                    success = False
                    details += ", No locations returned"
            
            self.log_test("Location Search (English)", success, details)
            return success
        except Exception as e:
            self.log_test("Location Search (English)", False, str(e))
            return False

    def test_weather_prediction_moscow(self):
        """Test weather prediction for Moscow"""
        try:
            payload = {
                "location": "Москва",
                "month": 8,
                "day": 15
            }
            
            response = requests.post(f"{self.base_url}/api/weather/predict", 
                                   json=payload, timeout=30)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                # Check required fields
                required_fields = ["weather_data", "ai_recommendation", "query_id", "timestamp"]
                missing_fields = [field for field in required_fields if field not in data]
                
                if missing_fields:
                    success = False
                    details += f", Missing fields: {missing_fields}"
                else:
                    # Check weather data structure
                    weather_data = data["weather_data"]
                    weather_required = ["temperature", "humidity", "wind_speed", "precipitation", "air_quality"]
                    missing_weather = [field for field in weather_required if field not in weather_data]
                    
                    if missing_weather:
                        success = False
                        details += f", Missing weather fields: {missing_weather}"
                    else:
                        details += f", Temp: {weather_data['temperature']}°C, Wind: {weather_data['wind_speed']}m/s"
                        
                        # Check AI recommendation structure
                        ai_rec = data["ai_recommendation"]
                        ai_required = ["recommendation", "risk_level", "activities", "preparation_tips"]
                        missing_ai = [field for field in ai_required if field not in ai_rec]
                        
                        if missing_ai:
                            success = False
                            details += f", Missing AI fields: {missing_ai}"
                        else:
                            details += f", Risk: {ai_rec['risk_level']}, Activities: {len(ai_rec['activities'])}"
            
            self.log_test("Weather Prediction (Moscow)", success, details)
            return success, data.get("query_id") if success else None
        except Exception as e:
            self.log_test("Weather Prediction (Moscow)", False, str(e))
            return False, None

    def test_weather_prediction_coordinates(self):
        """Test weather prediction with coordinates"""
        try:
            payload = {
                "location": "55.7558, 37.6176",  # Moscow coordinates
                "month": 7,
                "day": 20
            }
            
            response = requests.post(f"{self.base_url}/api/weather/predict", 
                                   json=payload, timeout=30)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                if "weather_data" in data and "ai_recommendation" in data:
                    details += ", Valid response structure"
                else:
                    success = False
                    details += ", Invalid response structure"
            
            self.log_test("Weather Prediction (Coordinates)", success, details)
            return success
        except Exception as e:
            self.log_test("Weather Prediction (Coordinates)", False, str(e))
            return False

    def test_weather_prediction_no_date(self):
        """Test weather prediction without date (should use current date)"""
        try:
            payload = {
                "location": "Санкт-Петербург"
            }
            
            response = requests.post(f"{self.base_url}/api/weather/predict", 
                                   json=payload, timeout=30)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                if "weather_data" in data:
                    query_date = data["weather_data"].get("query_date", {})
                    details += f", Date used: {query_date.get('day')}/{query_date.get('month')}"
                else:
                    success = False
                    details += ", No weather data in response"
            
            self.log_test("Weather Prediction (No Date)", success, details)
            return success
        except Exception as e:
            self.log_test("Weather Prediction (No Date)", False, str(e))
            return False

    def test_weather_prediction_invalid_location(self):
        """Test weather prediction with invalid location"""
        try:
            payload = {
                "location": "InvalidCityNameThatDoesNotExist12345"
            }
            
            response = requests.post(f"{self.base_url}/api/weather/predict", 
                                   json=payload, timeout=15)
            success = response.status_code == 404  # Should return 404 for invalid location
            details = f"Status: {response.status_code}"
            
            if response.status_code == 404:
                details += ", Correctly returned 404 for invalid location"
            elif response.status_code == 500:
                details += ", Server error for invalid location"
                success = False
            else:
                success = False
                details += ", Unexpected status code for invalid location"
            
            self.log_test("Weather Prediction (Invalid Location)", success, details)
            return success
        except Exception as e:
            self.log_test("Weather Prediction (Invalid Location)", False, str(e))
            return False

    def test_csv_export(self, query_id):
        """Test CSV export functionality"""
        if not query_id:
            self.log_test("CSV Export", False, "No query_id available")
            return False
            
        try:
            response = requests.get(f"{self.base_url}/api/weather/export/{query_id}", timeout=15)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                content_type = response.headers.get('content-type', '')
                if 'text/csv' in content_type:
                    details += ", Correct CSV content type"
                    # Check if response contains CSV data
                    csv_content = response.text
                    if 'Location' in csv_content and 'Temperature_C' in csv_content:
                        details += ", Valid CSV headers found"
                    else:
                        success = False
                        details += ", Invalid CSV content"
                else:
                    success = False
                    details += f", Wrong content type: {content_type}"
            
            self.log_test("CSV Export", success, details)
            return success
        except Exception as e:
            self.log_test("CSV Export", False, str(e))
            return False

    def test_weather_history(self):
        """Test weather history endpoint"""
        try:
            response = requests.get(f"{self.base_url}/api/weather/history", timeout=15)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                if isinstance(data, list):
                    details += f", Found {len(data)} historical queries"
                else:
                    success = False
                    details += ", Response is not a list"
            
            self.log_test("Weather History", success, details)
            return success
        except Exception as e:
            self.log_test("Weather History", False, str(e))
            return False

    def test_ai_integration(self):
        """Test AI integration specifically"""
        try:
            payload = {
                "location": "Сочи",
                "month": 6,
                "day": 1
            }
            
            print("🤖 Testing AI integration (this may take 10-15 seconds)...")
            response = requests.post(f"{self.base_url}/api/weather/predict", 
                                   json=payload, timeout=45)
            success = response.status_code == 200
            details = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                ai_rec = data.get("ai_recommendation", {})
                
                # Check if AI recommendation has meaningful content
                recommendation = ai_rec.get("recommendation", "")
                activities = ai_rec.get("activities", [])
                tips = ai_rec.get("preparation_tips", [])
                
                if len(recommendation) > 10 and len(activities) > 0 and len(tips) > 0:
                    details += f", AI response: {len(recommendation)} chars, {len(activities)} activities, {len(tips)} tips"
                    
                    # Check if response is in Russian (basic check)
                    if any(char in recommendation for char in "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"):
                        details += ", Russian language detected"
                    else:
                        details += ", Warning: No Russian characters detected"
                else:
                    success = False
                    details += ", AI response appears incomplete or empty"
            
            self.log_test("AI Integration", success, details)
            return success
        except Exception as e:
            self.log_test("AI Integration", False, str(e))
            return False

    def run_all_tests(self):
        """Run all backend tests"""
        print("🚀 Starting NASA Weather API Backend Tests...")
        print(f"🌐 Testing against: {self.base_url}")
        print("=" * 60)
        
        # Basic connectivity
        if not self.test_api_root():
            print("❌ API root endpoint failed - stopping tests")
            return self.get_summary()
        
        # Location search tests
        self.test_location_search()
        self.test_location_search_english()
        
        # Weather prediction tests
        success, query_id = self.test_weather_prediction_moscow()
        self.test_weather_prediction_coordinates()
        self.test_weather_prediction_no_date()
        self.test_weather_prediction_invalid_location()
        
        # CSV export test (if we have a query_id)
        if query_id:
            self.test_csv_export(query_id)
        
        # History test
        self.test_weather_history()
        
        # AI integration test
        self.test_ai_integration()
        
        return self.get_summary()

    def get_summary(self):
        """Get test summary"""
        print("\n" + "=" * 60)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        print(f"✅ Success Rate: {(self.tests_passed/self.tests_run*100):.1f}%")
        
        if self.tests_passed < self.tests_run:
            print("\n❌ Failed Tests:")
            for result in self.test_results:
                if not result["success"]:
                    print(f"  - {result['test']}: {result['details']}")
        
        return {
            "total_tests": self.tests_run,
            "passed_tests": self.tests_passed,
            "success_rate": self.tests_passed/self.tests_run*100 if self.tests_run > 0 else 0,
            "test_results": self.test_results
        }

def main():
    tester = NASAWeatherAPITester()
    summary = tester.run_all_tests()
    
    # Return appropriate exit code
    return 0 if summary["success_rate"] >= 80 else 1

if __name__ == "__main__":
    sys.exit(main())