import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:grocery_track/data/local/cache_manager.dart';
import 'package:grocery_track/core/services/offline_sync_service.dart';
import 'package:grocery_track/features/kitchen/model/grocery_model.dart';
import 'package:grocery_track/features/kitchen/providers/kitchen_provider.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('Session & Cache Isolation Tests', () {
    setUp(() {
      SharedPreferences.setMockInitialValues({});
    });

    test('CacheManager.clearCache wipes groceries and AI insights', () async {
      final cache = CacheManager();
      await cache.saveGroceries([
        GroceryModel(
          id: 'item-user-a',
          name: 'User A Milk',
          category: 'Dairy',
          quantity: 1.0,
          unit: 'L',
          storageZone: 'fridge',
          status: 'fresh',
          freshnessScore: 100,
          purchaseDate: DateTime(2026, 12, 1),
        ),
      ]);
      await cache.saveAIInsights({'freshness_score': 90});

      expect((await cache.getCachedGroceries()).length, 1);
      expect(await cache.getCachedAIInsights(), isNotNull);

      await cache.clearCache();

      expect(await cache.getCachedGroceries(), isEmpty);
      expect(await cache.getCachedAIInsights(), isNull);
    });

    test('OfflineSyncService.clearQueue removes pending operations on logout', () async {
      final sync = OfflineSyncService();
      await sync.enqueueOperation(
        endpoint: '/groceries/123/consume/',
        method: 'POST',
        data: {'quantity': 1.0},
      );
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getStringList('offline_sync_queue'), isNotEmpty);

      await sync.clearQueue();
      expect(prefs.getStringList('offline_sync_queue'), isNull);
    });

    test('KitchenProvider.reset clears in-memory items immediately', () {
      final kitchen = KitchenProvider();
      kitchen.addConfirmedGroceries([
        GroceryModel(
          id: 'item-1',
          name: 'Spinach',
          category: 'Vegetables',
          quantity: 1.0,
          unit: 'pack',
          storageZone: 'fridge',
          status: 'fresh',
          freshnessScore: 100,
          purchaseDate: DateTime(2026, 12, 1),
        ),
      ]);

      expect(kitchen.items.length, 1);
      kitchen.reset();
      expect(kitchen.items, isEmpty);
      expect(kitchen.isLoading, isFalse);
      expect(kitchen.isFetching, isFalse);
    });
  });
}

