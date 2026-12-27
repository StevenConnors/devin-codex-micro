#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>

typedef AXUIElementRef AX;

static id attr(id item, NSString *name) {
    CFTypeRef value = NULL;
    AXUIElementCopyAttributeValue((__bridge AX)item, (__bridge CFStringRef)name, &value);
    return CFBridgingRelease(value);
}

static BOOL hasClass(id item, NSString *name) {
    NSArray *classes = attr(item, @"AXDOMClassList");
    return [classes isKindOfClass:NSArray.class] && [classes containsObject:name];
}

// Stay in Desktop's own web area. Never descend into previews or chat history.
static void findComposers(id node, BOOL inWeb, NSMutableArray *matches, int depth) {
    if (depth > 90 || matches.count > 1) return;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXWebArea"]) {
        if (inWeb) return;
        inWeb = YES;
    }
    if ([role isEqual:@"AXGroup"]) {
        if (hasClass(node, @"@container/chat-history-container")) return;
        if (inWeb && hasClass(node, @"group/beard-band")) {
            [matches addObject:node];
            return;
        }
    }
    if ([role isEqual:@"AXButton"] || [role isEqual:@"AXStaticText"]) return;
    for (id child in attr(node, @"AXChildren")) findComposers(child, inWeb, matches, depth+1);
}

static void findButtons(id node, NSArray *labels, NSMutableArray *matches, int depth) {
    if (depth > 16 || matches.count > 1) return;
    NSString *role = attr(node, @"AXRole");
    if ([role isEqual:@"AXButton"]) {
        NSString *label = attr(node, @"AXDescription");
        if (label && [labels containsObject:label] && [attr(node, @"AXEnabled") boolValue])
            [matches addObject:node];
        return;
    }
    if ([role isEqual:@"AXWebArea"] || [role isEqual:@"AXTextArea"]) return;
    for (id child in attr(node, @"AXChildren")) findButtons(child, labels, matches, depth+1);
}

static BOOL visibleButton(id app, id target) {
    CGPoint origin;
    CGSize size;
    id pos = attr(target, @"AXPosition"), dimensions = attr(target, @"AXSize");
    if (!pos || !dimensions ||
        !AXValueGetValue((__bridge AXValueRef)pos, kAXValueCGPointType, &origin) ||
        !AXValueGetValue((__bridge AXValueRef)dimensions, kAXValueCGSizeType, &size) ||
        size.width <= 0 || size.height <= 0) return NO;
    AX hit = NULL;
    AXUIElementCopyElementAtPosition((__bridge AX)app, origin.x + size.width/2, origin.y + size.height/2, &hit);
    id item = CFBridgingRelease(hit);
    for (int i = 0; item && i < 6; i++, item = attr(item, @"AXParent")) {
        if ([item isEqual:target]) return YES;
    }
    return NO;
}

#include "decision.h"

static int fail(const char *reason) { puts(reason); return 1; }

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc < 2 || argc > 3) return 2;
        NSString *action = @(argv[1]);
        BOOL check = argc == 3 && !strcmp(argv[2], "--check");
        if (argc == 3 && !check) return 2;
        NSArray *labels = @{@"voice": @[@"Record voice prompt", @"Stop and edit"],
                            @"send": @[@"Send", @"Stop and send"]}[action];
        BOOL approve = [action isEqual:@"approve"];
        BOOL decision = approve || [action isEqual:@"decline"];
        if (!labels && !decision) return 2;
        NSTimeInterval start = NSProcessInfo.processInfo.systemUptime;
        NSRunningApplication *devin = NSWorkspace.sharedWorkspace.frontmostApplication;
        if (![devin.bundleIdentifier isEqual:@"com.exafunction.windsurf"] ||
            ![devin.bundleURL.lastPathComponent isEqual:@"Devin.app"])
            return fail("Focus Devin Desktop first.");
        if (!AXIsProcessTrusted()) return fail("Allow Devin in Privacy & Security → Accessibility.");
        id app = CFBridgingRelease(AXUIElementCreateApplication(devin.processIdentifier));
        AXUIElementSetAttributeValue((__bridge AX)app, CFSTR("AXManualAccessibility"), kCFBooleanTrue);
        id window = attr(app, @"AXFocusedWindow");
        if (!window || [attr(window, @"AXMinimized") boolValue]) return fail("Focus a Devin window.");
        id target;
        NSString *label;
        if (decision) {
            target = requestButton(app, window, approve);
            if (!target) return fail("Show one pending request with both decision buttons visible.");
            label = buttonLabel(target);
            if (NSProcessInfo.processInfo.systemUptime - start > 1.5 || !decisionLabel(label, approve))
                return fail("Request changed or expired.");
        } else {
            NSMutableArray *composers = [NSMutableArray array];
            findComposers(window, NO, composers, 0);
            if (composers.count != 1) return fail("Show one Agents chat composer.");
            NSMutableArray *buttons = [NSMutableArray array];
            findButtons(composers.firstObject, labels, buttons, 0);
            if (buttons.count != 1) return fail("No unique enabled composer action. Check the draft or recording.");
            target = buttons.firstObject;
            label = attr(target, @"AXDescription");
            if (!label || ![labels containsObject:label]) return fail("Composer action changed.");
        }
        if (!visibleButton(app, target)) return fail("Button not visible.");
        if (![attr(app, @"AXFrontmost") boolValue] || ![window isEqual:attr(app, @"AXFocusedWindow")] ||
            ![attr(target, @"AXEnabled") boolValue] ||
            ![label isEqual:(decision ? buttonLabel(target) : attr(target, @"AXDescription"))])
            return fail("Focus or button changed.");
        if (!check && AXUIElementPerformAction((__bridge AX)target, kAXPressAction) != kAXErrorSuccess)
            return fail("Devin did not accept the button press.");
        puts(label.UTF8String);
        return 0;
    }
}
