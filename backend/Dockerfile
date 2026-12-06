# Installation
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /app

# Copy dependencies
COPY pom.xml .
COPY .mvn/ .mvn/
COPY mvnw .
RUN chmod +x mvnw && ./mvnw dependency:go-offline -B

#Copy source files
COPY src/ src/
RUN ./mvnw package -DskipTests -B

# Start
FROM eclipse-temurin:21-jre-alpine
WORKDIR /app
COPY --from=build /app/target/*.jar app.jar

EXPOSE 8081
ENTRYPOINT ["java", "-jar", "app.jar"]
