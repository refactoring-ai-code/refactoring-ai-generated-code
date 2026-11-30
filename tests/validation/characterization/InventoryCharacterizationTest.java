package org.genesis.pilot;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.Map;
import org.junit.jupiter.api.Test;

class InventoryCharacterizationTest {
    @Test
    void caseDistinctIdentifiersTrackSeparateStock() {
        var inventory = new Inventory(Map.of("sku", 3, "SKU", 2));

        var receipt = inventory.placeOrder("sku", 2);

        assertEquals(new Inventory.OrderReceipt("sku", 2, 1), receipt);
        assertEquals(1, inventory.availableStock("sku"));
        assertEquals(2, inventory.availableStock("SKU"));
    }
}
