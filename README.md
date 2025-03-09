`/api/generate/rag` test command

curl -X POST "http://localhost:8080/api/generate/rag/" \
 -H "Content-Type: application/json" \
 -d '{"prompt": "Kimchi"}'

### DOCKER BUILD & RUN

docker-compose down
docker-compose up --build
