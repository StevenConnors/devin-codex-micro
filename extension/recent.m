#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>

typedef AXUIElementRef AX;
static id attr(id item, NSString *name) {
    CFTypeRef value = NULL;
    AXUIElementCopyAttributeValue((__bridge AX)item, (__bridge CFStringRef)name, &value);
    return CFBridgingRelease(value);
}

static BOOL hasClass(id node, NSString *name) {
    return [attr(node, @"AXDOMClassList") containsObject:name];
}

static BOOL recentLabel(id node, int depth) {
    if ([attr(node, @"AXRole") isEqual:@"AXStaticText"])
        return [attr(node, @"AXValue") isEqual:@"Recent"];
    if (depth > 0) for (id child in attr(node, @"AXChildren"))
        if (recentLabel(child, depth-1)) return YES;
    return NO;
}

static id recentList(id node, BOOL sidebar, int depth) {
    if (depth > 65) return nil;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXGroup"]) {
        if (hasClass(node, @"group/sidebar")) sidebar = YES;
        if (sidebar && hasClass(node, @"group/sidebar-label-row") && recentLabel(node, 5)) {
            for (id sibling in attr(attr(node, @"AXParent"), @"AXChildren"))
                if ([attr(sibling, @"AXRole") isEqual:@"AXList"]) return sibling;
            return nil;
        }
        if (hasClass(node, @"@container/chat-history-container")) return nil;
    }
    if ([role isEqual:@"AXList"] || [role isEqual:@"AXButton"] ||
        [role isEqual:@"AXStaticText"] || [role isEqual:@"AXTabGroup"]) return nil;
    for (id child in attr(node, @"AXChildren")) {
        id result = recentList(child, sidebar, depth+1);
        if (result) return result;
    }
    return nil;
}

static CGRect bounds(id node) {
    CGRect result = CGRectZero;
    id pos = attr(node, @"AXPosition"), size = attr(node, @"AXSize");
    if (!pos || !size ||
        !AXValueGetValue((__bridge AXValueRef)pos, kAXValueCGPointType, &result.origin) ||
        !AXValueGetValue((__bridge AXValueRef)size, kAXValueCGSizeType, &result.size)) return CGRectZero;
    return result;
}

static CGRect viewport(id list, id window) {
    CGRect clip = bounds(window);
    id parent = attr(list, @"AXParent");
    for (id child in attr(parent, @"AXChildren")) {
        if (hasClass(child, @"group/sidebar-label-row")) {
            CGFloat top = MAX(CGRectGetMaxY(bounds(child)), CGRectGetMinY(clip));
            clip = CGRectMake(clip.origin.x, top, clip.size.width, CGRectGetMaxY(clip)-top);
        }
    }
    for (int i=0; parent && i<12; i++,parent=attr(parent, @"AXParent")) {
        if (hasClass(parent, @"overflow-y-auto") || hasClass(parent, @"group/sidebar"))
            clip = CGRectIntersection(clip, bounds(parent));
        if (hasClass(parent, @"group/sidebar")) return clip;
    }
    return CGRectZero;
}

static NSString *sidebarState(NSArray *children, id link) {
    NSString *state = @"assigned";
    NSString *title = attr(link, @"AXDescription");
    for (id item in children) {
        if ([item isEqual:link]) continue;
        NSString *role = attr(item, @"AXRole");
        if (([role isEqual:@"AXLink"] || [role isEqual:@"AXPopUpButton"]) &&
            hasClass(item, @"text-green")) {
            NSString *badge = [attr(item, @"AXDescription") lowercaseString];
            if ([badge containsString:@"open pull request"] && ![badge containsString:@"draft"])
                return @"review";
        }
        if (![role isEqual:@"AXStaticText"]) continue;
        NSString *value = attr(item, @"AXValue");
        if (![value isKindOfClass:NSString.class] || [value isEqual:title]) continue;
        if ([value isEqual:@"Working"]) state = @"working";
        if ([value isEqual:@"Waiting"] || [value hasPrefix:@"Waiting for "] ||
            [value hasPrefix:@"Devin is waiting for "]) state = @"waiting";
    }
    return state;
}

static void collect(CGRect clip, id node, NSMutableArray *rows, int depth) {
    if (rows.count >= 6 || depth > 24) return;
    if (hasClass(node, @"opacity-0") || hasClass(node, @"grid-rows-[0fr]")) return;
    NSArray *children = attr(node, @"AXChildren");
    if (hasClass(node, @"group/button")) {
        // Only the full-row link identifies the chat. Status badges also have links.
        for (id child in children) {
            if (![attr(child, @"AXRole") isEqual:@"AXLink"] || !hasClass(child, @"inset-0")) continue;
            NSString *path = [attr(child, @"AXURL") path];
            if (![path hasPrefix:@"/sessions/"] || !CGRectIntersectsRect(clip, bounds(child))) return;
            [rows addObject:@{@"id": [path substringFromIndex:10],
                              @"state": sidebarState(children, child),
                              @"title": attr(child, @"AXDescription") ?: @"Untitled"}];
            return;
        }
        return;
    }
    for (id child in children) {
        if (rows.count >= 6) break;
        collect(clip, child, rows, depth+1);
    }
}

int main(void) {
    @autoreleasepool {
        NSRunningApplication *devin = [NSRunningApplication runningApplicationsWithBundleIdentifier:@"com.exafunction.windsurf"].firstObject;
        if (![devin.bundleURL.lastPathComponent isEqual:@"Devin.app"] || !AXIsProcessTrusted()) return 1;
        id app = CFBridgingRelease(AXUIElementCreateApplication(devin.processIdentifier));
        AXUIElementSetAttributeValue((__bridge AX)app, CFSTR("AXManualAccessibility"), kCFBooleanTrue);
        id window = attr(app, @"AXFocusedWindow");
        if (!window || [attr(window, @"AXMinimized") boolValue]) return 2;
        id list = recentList(window, NO, 0);
        if (!list) return 3;
        NSMutableArray *rows = [NSMutableArray array];
        collect(viewport(list, window), list, rows, 0);
        if (![window isEqual:attr(app, @"AXFocusedWindow")]) return 4;
        NSData *data = [NSJSONSerialization dataWithJSONObject:rows options:0 error:nil];
        if (!data) return 5;
        fwrite(data.bytes, 1, data.length, stdout);
    }
}
