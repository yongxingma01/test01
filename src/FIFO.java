import java.io.*;
import java.util.*;

public class FIFO {
    private static final int CACHE_SIZE = 50;  // 假设缓存大小为10
    private List<String> cache;  // 缓存，使用List模拟FIFO
    private int hits = 0;  // 命中次数
    private int misses = 0;  // 未命中次数

    public FIFO() {
        cache = new LinkedList<>();
    }

    public void read(String request) {
        // 判断是否命中
        if (cache.contains(request)) {
            hits++;  // 命中
        } else {
            misses++;  // 未命中
            if (cache.size() >= CACHE_SIZE) {
                cache.remove(0);  // 如果缓存已满，移除最早加入的请求
            }
            cache.add(request);  // 将新的请求加入缓存
        }
    }

    public double getHitRate() {
        return hits * 1.0 / (hits + misses);
    }

    public void runAndPrintStats(List<String> requests) {
        long startTime = System.nanoTime();  // 开始时间
        for (String request : requests) {
            read(request);  // 处理请求
        }
        long endTime = System.nanoTime();  // 结束时间

        double hitRate = getHitRate();  // 计算命中率
        long duration = (endTime - startTime) / 1_000_000;  // 纳秒转换为毫秒

        System.out.println("Hit Rate: " + hitRate);  // 输出命中率
        System.out.println("Total Requests: " + (hits + misses));  // 输出总请求数
        System.out.println("Execution Time (in milliseconds): " + duration);  // 输出运行时间（毫秒）
    }

    public static void main(String[] args) {
        String fileName = "src//trace.txt";  // 假设输入文件名为  trace.txt  1110.csv  twitter_cluster52.csv
        List<String> requests = new ArrayList<>();

        // 读取CSV文件
        try (BufferedReader br = new BufferedReader(new FileReader(fileName))) {
            String line;
            while ((line = br.readLine()) != null) {
                requests.add(line.trim());  // 读取每一行请求
            }
        } catch (IOException e) {
            e.printStackTrace();
        }

        // 创建FIFO缓存实例并运行
        FIFO fifoCache = new FIFO();
        fifoCache.runAndPrintStats(requests);
    }
}

