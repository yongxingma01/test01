import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;

public class LRU {
    private int capacity;
    private LinkedHashMap<String, Integer> cache;
    private int hitCount = 0;
    private int totalRequests = 0;

    // 构造函数
    public LRU(int capacity) {
        this.capacity = capacity;
        // 使用 LinkedHashMap 来保持访问顺序
        this.cache = new LinkedHashMap<>(capacity, 0.75f, true);
    }

    // 访问缓存并返回数据
    public Integer accessCache(String request) {
        totalRequests++;  // 每次访问时增加请求总数

        if (cache.containsKey(request)) {
            hitCount++;  // 如果命中，增加命中计数
            return cache.get(request);
        } else {
            if (cache.size() >= capacity) {
                // 当缓存满时，移除最不常用的元素（即最老的元素）
                String eldestKey = cache.keySet().iterator().next();
                cache.remove(eldestKey);
            }
            // 插入新的元素
            cache.put(request, 1);
            return null;
        }
    }

    // 计算命中率
    public double getHitRate() {
        return (double) hitCount / totalRequests;
    }
    public double getHit() {
        return (double) hitCount;
    }
    public double getTotal() {
        return (double) totalRequests;
    }
    // 获取缓存大小
    public int getSize() {
        return cache.size();
    }

    // 输出缓存内容
    public void printCache() {
        System.out.println("Cache: " + cache);
    }

    public static void main(String[] args) {
        long startTime = System.currentTimeMillis();  // 记录程序开始时间

        // 假设文件路径为 "input.txt"，需要根据实际文件路径修改
        String filePath = "src//1110.csv";//Cache_data.csv  trace.txt  1110.csv  twitter_cluster52.csv
        List<String> requests = readRequestsFromFile(filePath);

        int cacheSize = 50;  // 设置缓存大小
        LRU lru = new LRU(cacheSize);

        for (String request : requests) {
            lru.accessCache(request);
        }

        double hitRate = lru.getHitRate();
        long endTime = System.currentTimeMillis();  // 记录程序结束时间

        System.out.println("Cache size: " + lru.getSize());
        System.out.println("命中数" + lru.getHit() +"，总数：" +lru.getTotal());
        System.out.println("Cache hit rate: " + hitRate);
        System.out.println("Program execution time: " + (endTime - startTime) + " ms");
    }

    // 从文件中读取请求数据
    public static List<String> readRequestsFromFile(String filePath) {
        List<String> requests = new ArrayList<>();
        try (BufferedReader br = new BufferedReader(new FileReader(filePath))) {
            String line;
            while ((line = br.readLine()) != null) {
                requests.add(line.trim());
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
        return requests;
    }
}
