#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>

static id attr(id node, NSString *name) {
    CFTypeRef value = NULL;
    AXUIElementCopyAttributeValue((__bridge AXUIElementRef)node, (__bridge CFStringRef)name, &value);
    return CFBridgingRelease(value);
}

static BOOL current(id node) {
    id page = attr(node, @"AXARIACurrent");
    id value = attr(node, @"AXValue");
    return [page isEqual:@"page"] || [page isEqual:@"true"] ||
           [attr(node, @"AXSelected") isEqual:@YES] || [value isEqual:@YES] || [value isEqual:@"1"];
}

// The shell's web area has a static file URL. Inspect the service controls
// and the rendered rail in the focused window, including mouse navigation.
static BOOL scan(id node, BOOL sidebar, NSMutableDictionary *view, int depth) {
    NSMutableArray *rows = view[@"rows"];
    if (depth > 65) return NO;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXStaticText"] || [role isEqual:@"AXTextArea"] ||
        [role isEqual:@"AXImage"] || [role isEqual:@"AXMenuBar"]) return NO;
    NSArray *classes = attr(node, @"AXDOMClassList");
    if ([classes containsObject:@"@container/chat-history-container"] ||
        [classes containsObject:@"opacity-0"] || [classes containsObject:@"grid-rows-[0fr]"]) return NO;
    BOOL root = [classes containsObject:@"group/sidebar"];
    sidebar = sidebar || root;
    if ([role isEqual:@"AXLink"] || [role isEqual:@"AXButton"] || [role isEqual:@"AXRadioButton"]) {
        NSString *name = attr(node, @"AXDescription") ?: attr(node, @"AXTitle") ?: @"";
        NSString *path = [attr(node, @"AXURL") path];
        if ([path hasPrefix:@"/org/"]) {
            NSRange prefix = [path rangeOfString:@"^/org/[^/]+" options:NSRegularExpressionSearch];
            if (prefix.location != NSNotFound) path = [path substringFromIndex:NSMaxRange(prefix)];
        }
        if (!sidebar) {
            if ([name isEqual:@"Bots"] && current(node)) view[@"bots"] = @YES;
            if ([path hasPrefix:@"/sessions/"] &&
                ([@[@"Home", @"Sessions", @"Devin"] containsObject:name] || current(node)))
                view[@"session"] = path;
            return NO;
        }
        if ([path hasPrefix:@"/sessions/"] && current(node)) view[@"session"] = path;
        // Both pinned tiles and ordinary rows have these classes. Home,
        // View All and the settings menu can point to the very same URLs.
        if ([path hasPrefix:@"/bots/"] && [classes containsObject:@"focus-ring-inset"] &&
            [classes containsObject:@"relative"] && [classes containsObject:@"flex"] &&
            [classes containsObject:@"items-center"] && [classes containsObject:@"min-w-0"]) {
            view[@"bots"] = @YES;
            [rows addObject:@{@"id":path, @"title":name, @"selected":@(current(node))}];
        }
        return rows.count >= 6;
    }
    for (id child in attr(node, @"AXChildren")) {
        if (scan(child, sidebar, view, depth+1)) return YES;
    }
    // Stop at the end of the sidebar, before reaching the conversation.
    return root;
}

int main(void) {
    @autoreleasepool {
        NSRunningApplication *devin = [NSRunningApplication runningApplicationsWithBundleIdentifier:@"com.exafunction.windsurf"].firstObject;
        if (![devin.bundleURL.lastPathComponent isEqual:@"Devin.app"] || !AXIsProcessTrusted()) return 1;
        id app = CFBridgingRelease(AXUIElementCreateApplication(devin.processIdentifier));
        AXUIElementSetAttributeValue((__bridge AXUIElementRef)app, CFSTR("AXManualAccessibility"), kCFBooleanTrue);
        id window = attr(app, @"AXFocusedWindow");
        if (!window || [attr(window, @"AXMinimized") boolValue]) return 2;
        NSMutableDictionary *view = [@{@"bots":@NO, @"rows":[NSMutableArray array]} mutableCopy];
        scan(window, NO, view, 0);
        if (![window isEqual:attr(app, @"AXFocusedWindow")]) return 3;
        NSData *data = [NSJSONSerialization dataWithJSONObject:view options:0 error:NULL];
        if (!data) return 4;
        fwrite(data.bytes, 1, data.length, stdout);
        return 0;
    }
}
