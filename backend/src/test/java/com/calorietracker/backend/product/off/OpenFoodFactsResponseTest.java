package com.calorietracker.backend.product.off;

import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.math.BigDecimal;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;

class OpenFoodFactsResponseTest {
    private HttpServer server;
    private OpenFoodFactsClient client;

    @BeforeEach
    void startLocalApi() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.start();
        String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
        client = new OpenFoodFactsClient(new OffProperties(baseUrl, "test", 20, Duration.ofSeconds(5), 2, 10));
    }

    @AfterEach
    void stopLocalApi() {
        server.stop(0);
    }

    private void respondWith(String json) {
        byte[] body = json.getBytes(StandardCharsets.UTF_8);
        server.createContext("/search", exchange -> {
            try (exchange) {
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            }
        });
    }

    @Test
    void convertsKilojoulesAndSkipsIncompleteOrImplausibleProducts() {
        respondWith("""
                {"hits":[
                  {"code":" 123 ","product_name":" Oats ","nutriments":{
                    "energy-kj_100g":418.4,"proteins_100g":2.345,"fat_100g":0,"carbohydrates_100g":10}},
                  {"code":"456","product_name":"Missing nutrients"},
                  {"code":"789","product_name":"Out of range","nutriments":{
                    "energy-kcal_100g":100,"proteins_100g":101,"fat_100g":1,"carbohydrates_100g":10}}
                ]}
                """);

        var oats = new OffProduct("123", "Oats", new BigDecimal("100.00"), new BigDecimal("2.35"),
                new BigDecimal("0.00"), new BigDecimal("10.00"));
        assertEquals(List.of(oats), client.search("oats"));
    }

    @Test
    void prefersReportedCaloriesAndLimitsProductNameLength() {
        String name = "a".repeat(256);
        respondWith("""
                {"hits":[{"code":"42","product_name":"%s","nutriments":{
                  "energy-kcal_100g":70,"energy-kj_100g":418.4,
                  "proteins_100g":3,"fat_100g":2,"carbohydrates_100g":10}}]}
                """.formatted(name));

        var results = client.search("milk");

        assertEquals(1, results.size());
        assertEquals(new BigDecimal("70.00"), results.getFirst().kcal());
        assertEquals(name.substring(0, 255), results.getFirst().name());
    }

    @Test
    void missingHitsReturnsAnEmptyList() {
        respondWith("{}");

        assertEquals(List.of(), client.search("milk"));
    }
}
